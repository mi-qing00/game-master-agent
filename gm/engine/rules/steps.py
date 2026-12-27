"""Engine steps of a social round that need no model: setup, the player's action, applying an NPC's
validated reply, schedules, aims due, round-end rules, endings, status ticks and invariants (C4, C7).

The loop (gm/engine/session/loop.py) calls these in order and makes the model calls in between.
"""

import re
from dataclasses import dataclass
from typing import Any

from gm.core.dice import Dice
from gm.engine.models.protocol import InterpreterReply, NpcReply, SaidFact, SpokenLine
from gm.engine.models.world import (
    SOCIAL_SCHEMA_VERSION,
    Belief,
    CharacterState,
    ChronicleEvent,
    Detector,
    FactKind,
    LastTurn,
    Manner,
    QueuedTurn,
    SocialState,
    SocialWorld,
)
from gm.engine.rules import commands
from gm.engine.rules.chronicle import sentence
from gm.engine.rules.grid import area_of
from gm.engine.rules.hearing import Heard, audience, is_everyone, talking_with, volume_of
from gm.engine.rules.minds import appraise, judge_claim, pending_claims
from gm.engine.rules.primitives import Ctx, can_perceive, requirements_hold, run_effects
from gm.engine.rules.round import Round
from gm.engine.rules.speech import speak

WHY_PRIORITY = {"addressed": 0, "reaction": 1, "schedule": 2, "aim": 3}


def new_social_state(world: SocialWorld, session_id: str) -> SocialState:
    """The starting state, built entirely from the world file."""
    characters = {}
    for name, d in world.characters.items():
        others = [c for c in world.characters if c != name]
        scores = {} if d.player else {o: d.start_scores.get(o, d.start_scores.get("*", 0)) for o in others}
        beliefs = {f: Belief(stance="believed", source="self", strong=True) for f in d.knows}
        characters[name] = CharacterState(pos=d.pos, scores=scores, beliefs=beliefs)
    return SocialState(
        schema_version=SOCIAL_SCHEMA_VERSION, world_id=world.world_id, world_version=world.world_version,
        session_id=session_id, characters=characters,
        holders={item: d.holder for item, d in world.items.items()},
        fixtures={name: d.state for name, d in world.fixtures.items()},
        chronicle=seed_events(world, characters),
    )


def seed_events(world: SocialWorld, characters: dict[str, CharacterState]) -> list[ChronicleEvent]:
    """The world's seed as round-0 chronicle events (D47): what the characters remember from before play."""
    def name(who: str) -> str:
        return world.characters[who].name

    events = []
    for i, seed in enumerate(world.seed):
        area = world.area_of(characters[seed.actor].pos) if seed.actor else None
        if seed.kind == "said":
            text = f'{name(seed.actor)} said to {" and ".join(name(t) for t in seed.to)}: "{seed.words}"'
            data = {"words": seed.words, "to": list(seed.to), "told": list(seed.to), "everyone": False,
                    "volume": "talk", "facts": [], "seeded": True}
        else:
            text, data = seed.text, {"seeded": True}
        events.append(ChronicleEvent(seq=i, round=0, kind=seed.kind, actor=seed.actor, targets=list(seed.to),
                                     area=area, text=sentence(text), importance=seed.importance,
                                     witnesses={w: "full" for w in seed.witnesses}, data=data))
    return events


# ====================================================================== the player's action


def grounded(rnd: Round, speaker: str, facts: list[SaidFact], words: str) -> list[str]:
    """The facts whose quote is really in the words (D23). Words are compared as runs of word tokens, so
    case, punctuation and quote marks do not matter. Dropped facts are logged, never retried: a whole turn is
    worth more than one claim."""
    kept, dropped = split_by_quote(facts, words)
    if dropped:
        rnd.log("facts_dropped", speaker=speaker, facts=dropped, reason="quote not in the words")
    unstated = [f.id for f in facts if f.id in kept and not says_it(rnd.world, f)]
    if unstated:
        rnd.log("facts_dropped", speaker=speaker, facts=unstated, reason="quote does not say it")
    return [f for f in kept if f not in unstated]


def split_by_quote(facts: list[SaidFact], words: str) -> tuple[list[str], list[str]]:
    """(kept, dropped) fact ids: kept when the quote is a run of the words' tokens."""
    text = " " + " ".join(_tokens(words)) + " "
    kept, dropped = [], []
    for fact in facts:
        quote = " ".join(_tokens(fact.quote))
        (kept if quote and f" {quote} " in text else dropped).append(fact.id)
    return kept, dropped


def says_it(world: SocialWorld, fact: SaidFact) -> bool:
    """The quote holds one of the fact's `said_with` words, if the world gives any (D39)."""
    needed = world.facts[fact.id].said_with if fact.id in world.facts else []
    tokens = _tokens(fact.quote)
    return not needed or any(t.startswith(w.lower()) for w in needed for t in tokens)


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def spoken_lines(reading: InterpreterReply, speech: str) -> list[SpokenLine]:
    """Everything she says aloud. A reply in the older shape (the speech command with params.words) is one
    line."""
    if reading.lines:
        return list(reading.lines)
    if reading.command == speech and reading.params.get("words"):
        return [SpokenLine(to=reading.params.get("to") or "everyone", words=reading.params["words"],
                           facts=reading.facts, persuade=reading.persuade)]
    return []


def player_action(rnd: Round, reading: InterpreterReply) -> list[commands.Outcome]:
    """At most one move, what she says, then at most one deed (C1, D28)."""
    player = rnd.world.player_id
    outcomes = []
    speech = rnd.world.rules.speech_command
    lines = spoken_lines(reading, speech)
    move = merged_move(rnd, player, reading.move, reading.command, reading.params)
    deed = reading.command if reading.command not in (None, speech, "move") else None
    # D20: the message's manner belongs to what she does, not to walking over to do it.
    step = Manner.CALM if deed or lines else reading.manner
    if move:
        outcomes.append(commands.run(rnd, player, "move", {"to": move}, manner=step))
    # D21/D28: each line is heard, judged and answered as its own; said before the deed, as a request for
    # help comes before the act it asks help with. D30: each line carries its own tone; a line with none
    # takes the message's manner only when there is no deed for that manner to belong to.
    for line in lines:
        if rnd.state.ending is not None:
            break
        manner = line.manner or (Manner.CALM if deed else reading.manner)
        # T4/D32: empty means whoever she walked up to or is talking with; with no one, she speaks to the room.
        to = line.to or default_audience(rnd, player, None, move)
        # Words to no one in particular go to whoever hears them, at an ordinary voice unless she raises it.
        volume = volume_of(line.volume or (None if to else "talk"), to or "everyone")
        facts = grounded(rnd, player, line.facts, line.words)
        outcomes.append(commands.run(rnd, player, speech, {"to": to or "everyone", "words": line.words,
                                                           "volume": volume}, facts=facts,
                                     persuade=line.persuade, manner=manner))
    if deed and rnd.state.ending is None:
        params = dict(reading.params)
        verdict = commands.check(rnd, player, deed, params)
        if not reading.move and verdict.reach:
            # D18: the one refusal with a mechanical fix: walk up to what the deed needs her next to first
            # (still one move). D49: the refusal names the place, so a drawer counts as well as a person.
            rnd.log("fix", fix="walk there first", target=verdict.reach)
            outcomes.append(commands.run(rnd, player, "move", {"to": verdict.reach}, manner=Manner.CALM))
        outcomes.append(commands.run(rnd, player, deed, params, manner=reading.manner))
    return outcomes


def merged_move(rnd: Round, actor: str, move: str | None, command: str | None, params: dict[str, Any]) -> str | None:
    """Review T3: a reply that walks with command "move" instead of the move field still walks first, before
    anything is said, for the player and NPCs alike. A second destination is dropped and logged."""
    if command != "move":
        return move
    target = params.get("to")
    if move is None and isinstance(target, str) and target:
        rnd.log("move_merged", actor=actor, to=target)
        return target
    if target and target != move:
        rnd.log("dropped", npc=actor, what=f"a second move to {target}; already moving to {move}")
    return move


@dataclass(frozen=True)
class Refusal:
    """Why a message cannot be carried out: the engine's verdict, the reason in terms she can perceive, and where
    she would have to stand, when that gives nothing away."""

    outcome: commands.Outcome
    told: str
    reach: str | None = None


OUT_OF_EARSHOT = "out_of_earshot"


def refusal(rnd: Round, reading: InterpreterReply) -> Refusal | None:
    """The first part of the message the world would refuse, None when all of it can happen (D64).

    The whole message is carried out by `player_action` on a scratch copy, so the walk, the words and the deed
    each meet the state the ones before them left. Persuasion is left out: whether it lands is the dice's to
    say, once, in the turn itself (D64 records the limit)."""
    scratch = Round(world=rnd.world, state=rnd.state.model_copy(deep=True), dice=Dice(scripted=[]), number=rnd.number)
    unrolled = reading.model_copy(update={
        "persuade": False, "lines": [line.model_copy(update={"persuade": False}) for line in reading.lines]})
    outcomes = player_action(scratch, unrolled)
    speech = rnd.world.rules.speech_command
    said = iter(zip(spoken_lines(unrolled, speech), scratch.lines, strict=False))
    for outcome in outcomes:
        if outcome.ok and outcome.verb == speech:
            outcome = _heard(rnd, outcome, *next(said))
        if not outcome.ok:
            return _refused(rnd, scratch, reading, outcome)
    return None


def _heard(rnd: Round, spoken: commands.Outcome, line: SpokenLine, said: dict[str, Any]) -> commands.Outcome:
    """A line one of its named listeners could not hear counts as refused (D64). When she named no one, it goes
    to whoever of those she is talking with can hear it, and is refused only when none can."""
    unheard = said["unheard"]
    if not unheard or (not line.to and len(unheard) < len(said["to"])):
        return spoken
    who = " and ".join(rnd.name(p) for p in unheard)
    dead = [p for p in unheard if not rnd.state.characters[p].alive]
    reason, message = OUT_OF_EARSHOT, f"{who} would not hear a {said['volume']} from there."
    if dead:
        unheard, reason, message = dead, "target_dead", f"{' and '.join(rnd.name(p) for p in dead)} cannot hear anyone."
    return commands.Outcome(False, spoken.actor, spoken.verb, spoken.params, message, reason=reason,
                            out={"unheard": unheard}, about=unheard, plain=message)


def _refused(rnd: Round, scratch: Round, reading: InterpreterReply, outcome: commands.Outcome) -> Refusal:
    """The refusal with nothing in its reason she could not perceive from where she really stands: a rehearsal
    walks into rooms she has not entered, and meets things she cannot see (D53, D64)."""
    player, name = outcome.actor, rnd.name(outcome.actor)
    asked_for = set(commands.named_in(reading.params))
    reach = outcome.reach
    if reach not in asked_for and not all(can_perceive(rnd, player, x) for x in outcome.about or []):
        reach = None
    if outcome.about is None:
        return Refusal(outcome, outcome.message, reach)
    if outcome.verb == "move" and outcome.params.get("to") not in {walk_target(reading), *asked_for} \
            and outcome.about != [player]:
        # The engine chose this walk (D18): naming where it leads would give the place away.
        deed = str(reading.command).replace("_", " ")
        return Refusal(outcome, f"{name} cannot get close enough to {deed} right now.")
    unseen = [x for x in outcome.about if not can_perceive(rnd, player, x)]
    if unseen:
        things = " or ".join(f"the {rnd.name(x)}" if x in rnd.world.items else rnd.name(x) for x in unseen)
        return Refusal(outcome, f"{name} cannot see {things} from here.", reach)
    if area_of(rnd.world, rnd.state, player) == area_of(scratch.world, scratch.state, player):
        return Refusal(outcome, outcome.message, reach)
    if not outcome.about:
        return Refusal(outcome, f"{name} cannot tell from here whether that would work.", reach)
    return Refusal(outcome, outcome.plain or outcome.message, reach)  # a remedy describes the room she never entered


# ====================================================================== NPC turns


def judgment_categories(world: SocialWorld, npc: str) -> list[str]:
    return [a.category for a in world.characters[npc].appraisal if a.detector == Detector.JUDGMENT]


def apply_verdicts(rnd: Round, npc: str, beliefs: dict[str, str], judgments: list[Any]) -> None:
    """believe/doubt per pending claim, then judgment categories from the NPC's own table."""
    pending = {c.id for c in pending_claims(rnd.state, npc)}
    ignored = []
    for claim_id, verdict in beliefs.items():
        if claim_id in pending:
            judge_claim(rnd, npc, claim_id, verdict)
        else:
            ignored.append(claim_id)
    if ignored:
        # Models sometimes give opinions on facts they were not asked to judge; they change nothing (D24).
        rnd.log("ignored", npc=npc, what="verdicts on ids that are not claims to judge", ids=ignored)
    allowed = judgment_categories(rnd.world, npc)
    for judgment in judgments:
        if judgment.category not in allowed or judgment.toward not in rnd.world.characters:
            rnd.log("dropped", npc=npc, what=f"judgment {judgment.category} toward {judgment.toward}")
            continue
        appraise(rnd, npc, Detector.JUDGMENT, judgment.toward, category=judgment.category)


def default_audience(rnd: Round, speaker: str, addressed_by: str | None,
                     walked_to: str | None = None, aimed: str | None = None) -> list[str] | None:
    """Who words go to when the speaker named nobody (D32): whoever addressed it (an answer), else the person
    its deed is aimed at ("It's done running." as the hunter fires), else the person it just walked up to,
    else whoever it is talking with (its latest exchange, D45). None when there is no one: a shout is never a
    default, because a shout reaches the whole room, persuades everyone and alarms the watchful."""
    here = area_of(rnd.world, rnd.state, speaker)
    for person in (addressed_by, aimed, walked_to):
        if (person and person != speaker and person in rnd.world.characters
                and area_of(rnd.world, rnd.state, person) == here):
            return [person]  # D49: someone who has left the room is no one's default listener
    return talking_with(rnd, speaker) or None


def walk_target(reply) -> str | None:
    """Where a reply walks to: its move, or a move command's destination (merged_move's view)."""
    if reply.move:
        return reply.move
    to = reply.params.get("to") if reply.command == "move" else None
    return to if isinstance(to, str) else None


@dataclass(frozen=True)
class ReplyPlan:
    """What an NPC reply will do once its walk is made (D49). Built once, by plan_reply, from the state as it
    stands after the walk; apply_npc_turn carries it out and every reply check tests the same plan on a scratch
    copy, so a check and the turn it guards can never work the reply out differently.

        walk ──► deed (a non-speech command, if any) ──► words (to `to` at `volume`; None: no one hears)
    """
    deed: str | None
    deed_params: dict[str, Any]
    words: str | None
    to: list[str] | str | None
    volume: Any
    spoken: bool  # the words are the talk command itself (not said beside a deed)

    def steps(self, speech: str) -> list[tuple[str, dict[str, Any]]]:
        """The commands the engine will run, in order: the deed, then the words if anyone will hear them."""
        out = [(self.deed, self.deed_params)] if self.deed else []
        if self.words is not None and self.to is not None:
            out.append((speech, {"to": self.to, "words": self.words, "volume": self.volume}))
        return out


def plan_reply(walked: Round, npc: str, reply: NpcReply, addressed_by: str | None) -> ReplyPlan:
    """The plan for an NPC reply, on a round where its walk is already made (the real one in apply_npc_turn,
    after_walk's scratch copy in the checks). Words with no talk command become talk; words beside a deed are
    said to the default audience after it (D27). Nothing is logged here."""
    speech = walked.world.rules.speech_command
    command = None if reply.command == "move" else reply.command
    params = {} if command is None else dict(reply.params)
    deed = command if command not in (None, speech) else None
    words = reply.words if (reply.words or command == speech) else None
    if words is None:
        return ReplyPlan(deed, params if deed else {}, None, None, None, False)
    default = default_audience(walked, npc, addressed_by, walk_target(reply),
                               commands.aimed_at(walked, npc, deed, params if deed else {}))
    # D53: the reply's own "to"; the speech command's params are read only so recorded replies still replay.
    named = reply.to or (params.get("to") if command == speech else None)
    to = named or default
    asked = params.get("volume") if command == speech else None
    return ReplyPlan(deed, params if deed else {}, words or "", to, volume_of(asked or reply.volume, to),
                     spoken=deed is None)


def after_walk(rnd: Round, actor: str, move: str | None) -> Round:
    """The round as it will stand once `actor` has made its planned walk, on a scratch copy (D45, D47).

    The engine walks before anything is said, so whoever hears a reply, and whom it goes to when it names no
    one, depends on where the speaker ends up. Every check that judges a reply's words judges them here, so a
    check and the turn it guards can never disagree (scenario: the innkeeper walked into the kitchen talking
    to the girl; the check saw him still in the hall, mid-exchange with the woodcutter, and passed words the
    engine then dropped for want of anyone to hear them)."""
    if not move:
        return rnd
    scratch = Round(world=rnd.world, state=rnd.state.model_copy(deep=True), dice=Dice(scripted=[]),
                    number=rnd.number)
    return scratch if commands.run(scratch, actor, "move", {"to": move}).ok else rnd


def reply_heard(rnd: Round, npc: str, reply: NpcReply, addressed_by: str | None) -> Heard | None:
    """Who an NPC reply's words would reach, by its plan; None without words or without anyone to hear."""
    walked = after_walk(rnd, npc, walk_target(reply))
    plan = plan_reply(walked, npc, reply, addressed_by)
    if plan.words is None or plan.to is None:
        return None
    everyone = is_everyone(plan.to)
    named = [] if everyone else [t for t in (plan.to if isinstance(plan.to, list) else [plan.to]) if t]
    return audience(rnd.world, walked.state, npc, plan.volume, named, everyone)


def unheard_words(rnd: Round, npc: str, reply: NpcReply, addressed_by: str | None) -> bool:
    """Words in the reply that, by its plan, go to no one: nobody named, addressed, aimed at, walked up to or
    talked with in the room where they will be said (D32, D45, D49)."""
    plan = plan_reply(after_walk(rnd, npc, walk_target(reply)), npc, reply, addressed_by)
    return bool(plan.words) and plan.to is None


def last_words(rnd: Round, speaker: str, listeners: list[str], words: str, manner: Manner) -> None:
    """Words said with the deed that ended the night ("It's done running." as the shot lands) are still
    heard. Nothing is left to persuade or judge, so they carry no facts and roll nothing."""
    rnd.log("last_words", speaker=speaker, words=words)
    speak(Ctx(rnd=rnd, actor=speaker, params={"to": listeners, "words": words, "volume": "talk"},
              out={"manner": manner, "last_words": True}))


def dry_run(rnd: Round, actor: str, reply: NpcReply, addressed_by: str | None = None) -> commands.Outcome | None:
    """The first refusal the engine would give this NPC reply, found on a scratch copy of the state: the walk
    first, then the deed checked from where the walk ends. None when both would happen. Model proposes,
    engine decides; this lets a reply check send a refused plan back instead of losing the turn (D37). The
    player's message has its own check, `refusal`, which carries every part out (D64)."""
    scratch = Round(world=rnd.world, state=rnd.state.model_copy(deep=True), dice=Dice(scripted=[]),
                    number=rnd.number)
    move = walk_target(reply)
    if move:
        walked = commands.run(scratch, actor, "move", {"to": move})
        if not walked.ok:
            return walked
    # D49: the deed and the words exactly as apply_npc_turn will run them, defaults included.
    for command, params in plan_reply(scratch, actor, reply, addressed_by).steps(rnd.world.rules.speech_command):
        verdict = commands.check(scratch, actor, command, params)
        if not verdict.ok:
            return verdict
    return None


def turn_result(rnd: Round, npc: str, outcomes: list[commands.Outcome], unsaid: str | None = None) -> str:
    """What came of an NPC's turn, in words for its next briefing (D53): each deed done or refused and why."""
    world = rnd.world
    parts = []
    for outcome in outcomes:
        if not outcome.ok:
            parts.append(f"you could not {outcome.verb.replace('_', ' ')}: {outcome.message}")
        elif outcome.command is not None:
            parts.append(commands.describe(world, world.commands[outcome.command], npc,
                                           {k: v for k, v in outcome.params.items() if k != "words"}))
    if unsaid:
        parts.append(unsaid)
    return "; ".join(parts) or "you did nothing"


def still_here(rnd: Round, speaker: str, to: list[str] | str | None) -> list[str] | str | None:
    """The people named in `to` who are in the speaker's room now; None when no one is left (D65)."""
    if to is None or is_everyone(to):
        return to
    here = area_of(rnd.world, rnd.state, speaker)
    named = to if isinstance(to, list) else [to]
    return [p for p in named if rnd.state.characters[p].alive and area_of(rnd.world, rnd.state, p) == here] or None


def apply_npc_turn(rnd: Round, npc: str, reply: NpcReply, addressed_by: str | None) -> list[commands.Outcome]:
    """Apply one NPC's validated reply in queue order. Words without a command become talk; words with
    another command are said right after it (D27).

    Replies of one wave are written at the same moment and applied one by one, so the world may have moved on
    since this one was checked (D65): its words go to the named people still here, and a deed refused now takes
    the words and the gesture that went with it. Verdicts on what it heard stand."""
    rnd.state.characters[npc].acted_round = rnd.number
    if not rnd.state.characters[npc].alive:
        rnd.log("dropped", npc=npc, what="its reply: it died before its turn came")
        return []
    if rnd.state.ending is not None:
        # Its call was built before the night ended, so the reply answers a world that no longer is: logged,
        # not applied.
        rnd.log("after_ending", npc=npc, reply=reply.model_dump(exclude_defaults=True))
        return []
    apply_verdicts(rnd, npc, reply.beliefs, reply.judgments)
    outcomes = []
    move = merged_move(rnd, npc, reply.move, reply.command, reply.params)
    if move and rnd.state.ending is None:
        acts = reply.command not in (None, "move") or reply.words
        outcomes.append(commands.run(rnd, npc, "move", {"to": move}, manner=Manner.CALM if acts else reply.manner))
    plan = plan_reply(rnd, npc, reply, addressed_by)
    speech = rnd.world.rules.speech_command
    facts = grounded(rnd, npc, reply.facts, reply.words or "") if reply.words else []
    ended_here = deed_refused = False
    if plan.deed and rnd.state.ending is None:
        outcomes.append(commands.run(rnd, npc, plan.deed, plan.deed_params, manner=reply.manner))
        ended_here = rnd.state.ending is not None
        deed_refused = not outcomes[-1].ok
    to = plan.to if ended_here else still_here(rnd, npc, plan.to)
    unsaid = None
    if deed_refused:
        if plan.words or reply.gesture:
            rnd.log("dropped", npc=npc, what=f"the words and gesture that went with a refused {plan.deed}")
            unsaid = "you said nothing" if plan.words else None
    elif plan.words is not None and to is None:
        rnd.log("no_audience", npc=npc, words=plan.words)  # D32, D65: named no one, or everyone named has left
        unsaid = "your words reached no one"
    elif plan.words is not None:
        if ended_here:
            last_words(rnd, npc, to, plan.words, reply.manner)
        elif rnd.state.ending is None:
            # D27: an NPC may act and speak in one reply (detain someone and answer the girl); both happen. Only
            # talk reads facts and persuasion, so nothing counts twice.
            outcomes.append(commands.run(rnd, npc, speech, {"to": to, "words": plan.words,
                                                            "volume": plan.volume},
                                         facts=facts, persuade=reply.persuade, manner=reply.manner))
    rnd.state.characters[npc].last_turn = LastTurn(
        round=rnd.number, intent=reply.intent,
        result=turn_result(rnd, npc, outcomes, unsaid))
    if reply.gesture and not deed_refused:
        rnd.log("gesture", npc=npc, gesture=reply.gesture)
        for line in rnd.lines[::-1]:
            if line["speaker"] == npc:
                line["gesture"] = reply.gesture
                break
        else:
            rnd.lines.append({"speaker": npc, "to": [], "listeners": [], "words": "", "facts": [], "manner":
                              str(reply.manner), "everyone": False, "volume": None, "gesture": reply.gesture})
            here = area_of(rnd.world, rnd.state, npc)
            rnd.chronicle.record("said", f"{rnd.name(npc)} {reply.gesture.strip().rstrip('.')}.",
                                 witnesses=rnd.chronicle.policy.room(rnd, here), actor=npc, area=here,
                                 importance="low", words="", gesture=reply.gesture, line=len(rnd.lines) - 1)
    return outcomes


# ====================================================================== routines


def run_schedules(rnd: Round) -> None:
    """Engine-run steps, no model call. A scheduled move happens even if the NPC also spoke (D7)."""
    for npc in rnd.world.rules.npc_order:
        definition = rnd.world.characters[npc]
        if not rnd.state.characters[npc].alive:
            continue
        for step in definition.schedule:
            if step.turn != rnd.number:
                continue
            ctx = Ctx(rnd=rnd, actor=npc)
            if step.unless and any(requirements_hold(ctx, [node]) for node in step.unless):
                rnd.log("schedule", npc=npc, turn=step.turn, skipped="unless held")
                continue
            verb = step.do["command"]
            if verb != "move" and rnd.state.characters[npc].acted_round == rnd.number:
                rnd.log("schedule", npc=npc, turn=step.turn, skipped="already acted")
                continue
            rnd.log("schedule", npc=npc, turn=step.turn, command=verb, params=step.do.get("params", {}))
            commands.run(rnd, npc, verb, dict(step.do.get("params", {})))
            if verb != "move":
                rnd.state.characters[npc].acted_round = rnd.number


def aims_due(rnd: Round) -> list[QueuedTurn]:
    turns = []
    for npc in rnd.world.rules.npc_order:
        if not rnd.state.characters[npc].alive:
            continue
        used = rnd.state.characters[npc].aim_turns
        for index, aim in enumerate(rnd.world.characters[npc].aims):
            taken = used.get(str(index), [])
            if aim.times is not None and len(taken) >= aim.times:
                continue  # D47: a want pressed as often as the data allows is let go
            if taken and rnd.number - taken[-1] < aim.every:
                continue
            if aim.from_turn <= rnd.number <= aim.to_turn and requirements_hold(Ctx(rnd=rnd, actor=npc), aim.when):
                turns.append(QueuedTurn(npc=npc, why="aim", detail=aim.goal, since=rnd.number, aim=index))
                break
    return turns


def took_turn(rnd: Round, entry: QueuedTurn) -> None:
    """Note that a queued turn was taken: an aim's turns count toward its `times` and `every` (D47)."""
    if entry.why == "aim" and entry.aim is not None:
        rnd.state.characters[entry.npc].aim_turns.setdefault(str(entry.aim), []).append(rnd.number)


def witnesses_due(rnd: Round, acted: list[str]) -> list[str]:
    """Who gets a witness call this round (D54): every living NPC that took no turn and has claims to judge, or
    saw a deed aimed at it or done in anger (`rnd.witnesses`). Claims first, then the world's fixed order."""
    world, state = rnd.world, rnd.state
    order = {name: i for i, name in enumerate(world.rules.npc_order)}
    due = [n for n in world.characters if n != world.player_id and n not in acted and state.characters[n].alive
           and (pending_claims(state, n) or n in rnd.witnesses)]
    return sorted(due, key=lambda n: (not pending_claims(state, n), order.get(n, 99)))


def order_queue(world: SocialWorld, entries: list[QueuedTurn]) -> list[QueuedTurn]:
    """One entry per NPC, its most urgent reason first (the earliest event for that reason); then in the order
    of the events they answer, so a reply follows the line it answers (D44); ties in the world's fixed order."""
    best: dict[str, QueuedTurn] = {}
    for entry in entries:
        current = best.get(entry.npc)
        if current is None or (WHY_PRIORITY[entry.why], entry.seq) < (WHY_PRIORITY[current.why], current.seq):
            best[entry.npc] = entry
    order = {name: i for i, name in enumerate(world.rules.npc_order)}
    return sorted(best.values(), key=lambda e: (WHY_PRIORITY[e.why], e.seq, order.get(e.npc, 99)))


# ====================================================================== end of round


def end_round(rnd: Round) -> None:
    """Round-end rules and endings, then statuses tick down."""
    world, state = rnd.world, rnd.state
    for rule in world.world_rules:
        if rule.on != "round_end" or state.ending is not None:
            continue
        ctx = Ctx(rnd=rnd, actor=world.player_id)
        if requirements_hold(ctx, rule.requires):
            rnd.log("rule", rule=rule.id)
            commands.show_rule(rnd, rule, None, None, area_of(world, state, world.player_id))
            run_effects(ctx, rule.then)
    for name, me in state.characters.items():
        expired = [s for s in me.statuses if s.until is not None and s.until <= rnd.number]
        for status in expired:
            rnd.log("status_ended", who=name, status=status.name)
        me.statuses = [s for s in me.statuses if s not in expired]


def invariants(world: SocialWorld, state: SocialState, rnd: Round | None = None,
               acted: list[str] | None = None) -> list[str]:
    """Checks after every round (C7). An empty list means the round was sound."""
    problems = []
    wolves = [c for c, d in world.characters.items() if "werewolf" in d.tags]
    if len(wolves) > 1:
        problems.append(f"more than one werewolf: {wolves}")
    for npc, me in state.characters.items():
        believed = {world.facts[f].about for f, b in me.beliefs.items()
                    if b.stance == "believed" and world.facts[f].kind == FactKind.ACCUSATION}
        if len(believed) > 1 and npc != world.player_id:
            problems.append(f"{npc} believes accusations against {sorted(believed)}")
        heard = {c.fact: c for c in me.claims}
        for fact, belief in me.beliefs.items():
            if belief.source in ("self", "seen", "inspect", "rule"):
                if belief.source == "self" and fact not in world.characters[npc].knows:
                    problems.append(f"{npc} holds {fact} as authored but was never given it")
                continue
            if belief.source not in world.characters:
                problems.append(f"{npc} holds {fact} from an unknown source {belief.source}")
            elif npc != world.player_id and fact not in heard:
                problems.append(f"{npc} believes {fact} from {belief.source} with no claim behind it")
        for other, value in me.scores.items():
            start = world.characters[npc].start_scores
            base = start.get(other, start.get("*", 0))
            logged = sum(c.delta for c in state.score_log if c.npc == npc and c.toward == other)
            if base + logged != value:
                problems.append(f"{npc}'s score toward {other} moved outside the score log")
    if state.shots > 1:
        problems.append(f"{state.shots} silver bullets fired")
    if acted is not None:
        twice = {n for n in acted if acted.count(n) > 1}
        if twice:
            problems.append(f"acted more than once this round: {sorted(twice)}")
    return problems
