"""The social layer of a round: beliefs, claims, suspicion scores and detectors.

Everything here is engine code: it decides from data and state, never from a model. Models only
reach it through closed-list replies the loop has validated (believe/doubt per claim, judgment
categories from the NPC's own table, a one-werewolf choice). Brief C2 and C3.

A `Round` collects what happens during one player message: structured log records (the engine's trace),
its chronicle (what happened in the world and who perceived it, D44), the dice lines for the player's screen
(rolls), NPC turns to queue and the lines spoken. Her screen's notices are read from the chronicle events she
witnessed, with the rolls placed among them (D53.10): one source for what happened to her.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from gm.core.dice import Dice
from gm.engine.models.world import (
    Belief,
    Claim,
    Detector,
    EventMatch,
    FactKind,
    JournalLine,
    Manner,
    QueuedTurn,
    ScoreChange,
    SocialState,
    SocialWorld,
)
from gm.engine.rules.chronicle import Chronicle, sentence

FIRST_HAND = ("self", "seen", "inspect")


@dataclass
class Action:
    """One command as the world perceived it (only legal ones become actions)."""

    actor: str
    verb: str
    params: dict[str, Any]
    area: str | None
    targets: list[str] = field(default_factory=list)
    manner: Manner = Manner.CALM
    facts: list[str] = field(default_factory=list)
    shout: bool = False
    private: bool = False  # a conversation: outsiders see that it happens, not what is said

    def item(self) -> str | None:
        return self.params.get("item")


@dataclass
class Round:
    world: SocialWorld
    state: SocialState
    dice: Dice
    number: int
    records: list[dict[str, Any]] = field(default_factory=list)
    mechanics: list[dict[str, Any]] = field(default_factory=list)  # dice lines, each placed by chronicle seq
    queue: list[QueuedTurn] = field(default_factory=list)
    lines: list[dict[str, Any]] = field(default_factory=list)
    persuaded: set[str] = field(default_factory=set)
    persuaded_by: dict[str, set[str]] = field(default_factory=dict)  # listener -> speakers whose words landed
    # D54: who saw a deed aimed at them or done in anger and may want to judge it; what they saw is in the
    # chronicle, so this only says who gets a witness call.
    witnesses: set[str] = field(default_factory=set)
    rolls: list[int] = field(default_factory=list)
    rolled: dict[tuple[str, str], bool] = field(default_factory=dict)  # (speaker, listener) -> landed
    sink: Callable[[dict[str, Any]], None] | None = None
    chronicle: Chronicle = field(init=False)

    def __post_init__(self) -> None:
        from gm.engine.rules.scheduler import TurnScheduler  # the scheduler reads rounds; imported here, not at the top

        self.chronicle = Chronicle(self, listeners=[TurnScheduler()])

    def log(self, kind: str, **data: Any) -> None:
        record = {"kind": kind, "round": self.number, **data}
        self.records.append(record)
        if self.sink is not None:
            self.sink(record)

    def notice(self, kind: str, text: str) -> None:
        """A mechanical line for the player's screen (a roll): numbers, never world events, which are chronicle
        events instead. It is placed among her chronicle notices where it happened. Like every event it starts
        with a capital: names are stored mid-sentence ("the Chef handles the silver"), D48."""
        text = sentence(text)
        seq = len(self.state.chronicle) + len(self.chronicle.pending)
        self.mechanics.append({"kind": kind, "text": text, "seq": seq})
        self.log("notice", notice_kind=kind, text=text)

    @property
    def notices(self) -> list[dict[str, str]]:
        """The player's screen notices this round, in order (D53.10)."""
        from gm.engine.rules.chronicle import screen_notices

        return screen_notices(self)

    def name(self, who: str | None) -> str:
        if who is None:
            return "nobody"
        return self.world.name_of(who)

    def request(self, npc: str, why: str, detail: str, seq: int = 0) -> None:
        """Queue a turn (the TurnScheduler's only way to give one)."""
        if npc == self.world.player_id or not self.state.characters[npc].alive:
            return
        self.queue.append(QueuedTurn(npc=npc, why=why, detail=detail, since=self.number,  # type: ignore[arg-type]
                                     seq=seq))


# ====================================================================== scores


def score(world: SocialWorld, state: SocialState, npc: str, toward: str) -> int:
    return state.characters[npc].scores.get(toward, 0)


def label(world: SocialWorld, state: SocialState, npc: str, toward: str) -> str:
    return world.label(score(world, state, npc, toward))


def change_score(rnd: Round, npc: str, toward: str, category: str, detector: str, delta: int,
                 cause: str | None = None, set_at_least: int | None = None) -> None:
    """The only way a score moves. Logs the change and handles a crossing into or out of hostile."""
    world, state = rnd.world, rnd.state
    if npc == world.player_id or npc == toward or toward not in state.characters:
        return
    before = score(world, state, npc, toward)
    after = max(before, set_at_least) if set_at_least is not None else max(0, before + delta)
    if after == before:
        return
    state.characters[npc].scores[toward] = after
    old, new = world.label(before), world.label(after)
    state.score_log.append(ScoreChange(round=rnd.number, npc=npc, toward=toward, category=category,
                                       detector=detector, delta=after - before, after=after, cause=cause))
    rnd.log("appraisal", npc=npc, toward=toward, category=category, detector=detector, change=after - before,
            score=after, label=new, crossed=f"{old} -> {new}" if old != new else None)
    # D44/D46: a crossing is a change inside the NPC, not an event: it gives no turn and does nothing on its
    # own. What the NPC does about it (hold someone at gunpoint) is its own choice, on its turn.


def appraise(rnd: Round, witness: str, detector: Detector, actor: str, *, category: str | None = None,
             action: Action | None = None, cause: str | None = None, toward: str | None = None) -> None:
    """Apply every matching entry of the witness's appraisal table toward the actor."""
    definition = rnd.world.characters[witness]
    for entry in definition.appraisal:
        if entry.detector != detector or (category is not None and entry.category != category):
            continue
        if detector == Detector.EVENT and (action is None or entry.match is None
                                            or not matches(rnd, entry.match, action, witness)):
            continue
        if detector == Detector.MANNER and (action is None or action.manner not in entry.manners):
            continue
        if (detector == Detector.MANNER and action.verb == rnd.world.rules.speech_command
                and _manner_counted_recently(rnd, witness, toward or actor, entry.category)):
            rnd.log("manner_repeat", npc=witness, toward=toward or actor, category=entry.category)
            continue
        change_score(rnd, witness, toward or actor, entry.category, detector.value, entry.change, cause=cause)


def _manner_counted_recently(rnd: Round, witness: str, toward: str, category: str) -> bool:
    window = rnd.world.rules.manner_repeat_rounds
    return any(c.npc == witness and c.toward == toward and c.category == category and c.detector == "manner"
               and not c.undone and rnd.number - c.round < window for c in rnd.state.score_log)


def matches(rnd: Round, m: EventMatch, action: Action, witness: str | None = None) -> bool:
    world = rnd.world
    if m.command and action.verb not in m.command:
        return False
    item = action.item()
    if m.item is not None and item != m.item:
        return False
    if m.item_tag is not None and (item is None or m.item_tag not in world.items[item].tags):
        return False
    if m.actor is not None and action.actor != m.actor:
        return False
    if m.target is not None and m.target != "any":
        wanted = witness if m.target == "self" else m.target
        if wanted not in action.targets:
            return False
    for tag, present in ((m.target_tag, True), (m.target_not_tag, False)):
        if tag is None:
            continue
        if not action.targets:
            return False
        if any((tag in world.characters[t].tags) != present for t in action.targets if t in world.characters):
            return False
    if m.fact is not None and m.fact not in action.facts:
        return False
    if m.shout is not None and action.shout != m.shout:
        return False
    return True


# ====================================================================== beliefs


def believes(state: SocialState, who: str, fact: str) -> bool:
    belief = state.characters[who].beliefs.get(fact)
    return belief is not None and belief.stance == "believed"


def believe(rnd: Round, who: str, fact: str, source: str, *, strong: bool | None = None) -> None:
    """Record that `who` believes `fact`, then run what follows: rules, accusations, contradictions."""
    state = rnd.state
    me = state.characters[who]
    if not me.alive:
        return
    if rnd.world.facts[fact].kind == FactKind.ACCUSATION and rnd.world.facts[fact].about == who:
        # Everyone knows what they are: no claim or deduction makes the woodcutter "believe" he is the
        # werewolf, or the chef that he is (scenario: the clue chain ran for the wolf himself).
        rnd.log("belief_skipped", who=who, fact=fact, reason="about themselves")
        return
    strong = source in FIRST_HAND if strong is None else strong
    current = me.beliefs.get(fact)
    if current and current.stance == "believed" and (current.strong or not strong):
        # D53: nothing is learned. How a fact was learned (source, strong) and who else said it (speakers) are
        # kept apart: a known fact heard again writes no journal line and fires no rules. A new speaker is
        # support only behind hearsay (accusation_support); behind first-hand knowledge it changes nothing.
        _heard_again(rnd, who, fact, source, current)
        return
    speakers = list(current.speakers) if current else []
    if source in rnd.world.characters and source not in speakers:
        speakers.append(source)
    keep_strong = bool(current and current.stance == "believed" and current.strong)
    me.beliefs[fact] = Belief(stance="believed", source=current.source if keep_strong else source,
                              strong=strong or keep_strong, speakers=speakers, since=rnd.number)
    if who == rnd.world.player_id:
        # The player's knowledge is a notebook of what she saw and heard, not a verdict on it (D24).
        rnd.log("journal", who=who, fact=fact, source=source, strength="strong" if strong or keep_strong else "hearsay")
        text = rnd.world.facts[fact].text
        heard_from = rnd.name(source) if source in rnd.world.characters else None
        kind = rnd.world.facts[fact].kind
        if kind == FactKind.LIE:
            note = text  # lies are written as reports already ("The woodcutter says ...")
        elif heard_from and not strong:
            note = f"{heard_from[0].upper() + heard_from[1:]} told you: {text}"
        else:
            note = f"You know: {text}"
        rnd.state.journal.append(_journal(rnd, note))
    else:
        rnd.log("belief", who=who, fact=fact, stance="believe",
                strength="strong" if strong or keep_strong else "hearsay", source=me.beliefs[fact].source)
    _after_belief(rnd, who, fact)


def _heard_again(rnd: Round, who: str, fact: str, source: str, current: Belief) -> None:
    """A believed fact reaches `who` again (D53): only a new hearsay speaker adds anything, and only support."""
    if current.strong or source not in rnd.world.characters or source in current.speakers:
        rnd.log("belief_known", who=who, fact=fact, source=source,
                held="first-hand" if current.strong else "hearsay")
        return
    current.speakers.append(source)
    rnd.log("belief_support", who=who, fact=fact, source=source, speakers=list(current.speakers))
    _reevaluate_accusations(rnd, who, fact)


def _reevaluate_accusations(rnd: Round, who: str, fact: str) -> None:
    """The accusations `fact` is (or supports), weighed again."""
    world = rnd.world
    if world.facts[fact].kind == FactKind.ACCUSATION:
        evaluate_accusation(rnd, who, fact)
    for accusation, definition in world.facts.items():
        if fact in definition.supported_by and believes(rnd.state, who, accusation):
            evaluate_accusation(rnd, who, accusation)


def _journal(rnd: Round, text: str):
    return JournalLine(round=rnd.number, text=text)


def _after_belief(rnd: Round, who: str, fact: str) -> None:
    world = rnd.world
    _reevaluate_accusations(rnd, who, fact)
    check_contradictions(rnd, who)
    for rule in world.world_rules:
        if rule.on == "belief" and fact in rule.believes and all(believes(rnd.state, who, f) for f in rule.believes):
            # Late import, a real cycle: a belief fires world rules, whose effects (primitives) add beliefs.
            from gm.engine.rules.commands import show_rule
            from gm.engine.rules.grid import area_of
            from gm.engine.rules.primitives import Ctx, requirements_hold, run_effects

            ctx = Ctx(rnd=rnd, actor=who, params={"believer": who})
            if requirements_hold(ctx, rule.requires):
                rnd.log("rule", rule=rule.id, who=who)
                # A belief is unseen, but what it makes someone do may not be (D46): the rule's look shows it.
                show_rule(rnd, rule, who, None, area_of(world, rnd.state, who))
                strong = any(rnd.state.characters[who].beliefs[f].strong for f in rule.believes)
                run_effects(ctx, rule.then, rule_strong=strong)


def doubt(rnd: Round, who: str, fact: str, reason: str) -> None:
    """`who` no longer believes `fact`. The score changes that rested on it are undone."""
    me = rnd.state.characters[who]
    current = me.beliefs.get(fact)
    if current is not None and current.stance == "doubted":
        return
    source = current.source if current else reason
    me.beliefs[fact] = Belief(stance="doubted", source=source, strong=False,
                              speakers=list(current.speakers) if current else [], since=rnd.number)
    rnd.log("belief", who=who, fact=fact, stance="doubt", reason=reason)
    _undo(rnd, who, fact)
    for accusation, definition in rnd.world.facts.items():
        if fact in definition.supported_by and believes(rnd.state, who, accusation):
            _undo(rnd, who, accusation)
            evaluate_accusation(rnd, who, accusation)


def _undo(rnd: Round, npc: str, cause: str) -> None:
    for change in rnd.state.score_log:
        if change.npc == npc and change.cause == cause and not change.undone:
            change.undone = True
            change_score(rnd, npc, change.toward, f"undo {change.category}", "undo", -change.delta)


# ====================================================================== accusations (C2)


def accusation_support(rnd: Round, who: str, accusation: str) -> tuple[bool, set[str]]:
    """(strong, hearsay speakers) behind a believed accusation: its own belief and its supports."""
    beliefs = rnd.state.characters[who].beliefs
    strong, speakers = False, set()
    for fact in [accusation, *rnd.world.facts[accusation].supported_by]:
        belief = beliefs.get(fact)
        if belief is None or belief.stance != "believed":
            continue
        strong = strong or belief.strong
        speakers |= set(belief.speakers)
    return strong, speakers - {who}


def evaluate_accusation(rnd: Round, who: str, accusation: str) -> None:
    """Strong support or two speakers: hostile toward the accused; one hearsay support: +30 (D5)."""
    world, state = rnd.world, rnd.state
    accused = world.facts[accusation].about
    if accused is None or accused == who or who == world.player_id:
        return
    strong, speakers = accusation_support(rnd, who, accusation)
    applied = sum(c.delta for c in state.score_log if c.npc == who and c.cause == accusation and not c.undone)
    if strong or len(speakers) >= 2:
        change_score(rnd, who, accused, "accusation", "evidence", 0, cause=accusation,
                     set_at_least=world.rules.hostile_score)
    elif speakers and applied <= 0:
        change_score(rnd, who, accused, "accusation", "evidence", world.rules.accusation_hearsay, cause=accusation)
    _one_werewolf(rnd, who, accusation)


def _one_werewolf(rnd: Round, who: str, new: str) -> None:
    """There is one werewolf (D54): a character never holds two accusations against different people.

    The newly believed accusation replaces the old one. A claim's verdict was given with the conflict shown
    ("conflicts with" in the judgment view), so believing it is the character's choice; a belief that comes
    from evidence is the freshest thing it knows. One exception, from D53's knowing versus being told: an
    accusation backed by the character's own evidence is not replaced by one that is not; the new one is
    doubted instead."""
    world = rnd.world
    if not believes(rnd.state, who, new):
        return
    others = [f for f, d in world.facts.items() if d.kind == FactKind.ACCUSATION and f != new
              and believes(rnd.state, who, f) and d.about != world.facts[new].about]
    for old in others:
        keep_old = accusation_support(rnd, who, old)[0] and not accusation_support(rnd, who, new)[0]
        loser = new if keep_old else old
        rnd.log("one_werewolf", npc=who, keeps=old if keep_old else new, doubts=loser,
                why="own evidence over hearsay" if keep_old else "the newer belief")
        doubt(rnd, who, loser, "one werewolf")
        if keep_old:
            return


# ====================================================================== claims and detectors (C3)


def add_claim(rnd: Round, listener: str, fact: str, speaker: str) -> Claim | None:
    """A fact reaches a listener as hearsay. The player simply takes it in; an NPC judges it later."""
    state, world = rnd.state, rnd.world
    if listener == world.player_id:
        believe(rnd, listener, fact, speaker)
        return None
    definition = world.facts[fact]
    if definition.kind == FactKind.ACCUSATION and definition.about == listener:
        # D54: everyone knows what they are (`believe` already refuses the belief), so an accusation about the
        # listener is nothing to judge. The accused answers it in a reaction turn (the scheduler), not a verdict.
        rnd.log("claim_skipped", who=listener, fact=fact, source=speaker, reason="about themselves")
        return None
    held = state.characters[listener].beliefs.get(fact)
    if held is not None and held.stance == "believed" and held.strong:
        # D53: no one judges hearsay about what they know first-hand; the claim would only be noise.
        rnd.log("belief_known", who=listener, fact=fact, source=speaker, held="first-hand")
        return None
    claim = Claim(id=f"c{state.next_id}", fact=fact, speaker=speaker, round=rnd.number)
    state.next_id += 1
    state.characters[listener].claims.append(claim)
    rnd.log("claim", listener=listener, fact=fact, speaker=speaker, claim=claim.id)
    if _exposed(rnd, listener, fact):
        _expose(rnd, listener, claim)
        return claim
    return claim


def _clue_credit(rnd: Round, listener: str, speaker: str, fact: str) -> None:
    """The speaker gets credit for a fact that completes a chain, when the listener believes it (C2).

    Paid on the believe verdict, not on hearing, so a doubted clue earns nothing however often it is
    repeated; once per (listener, speaker, fact); stored under the fact so doubting it later undoes it."""
    state = rnd.state
    if believes(state, listener, fact):
        return
    if any(c.npc == listener and c.toward == speaker and c.cause == fact and c.detector == Detector.CLUE.value
           for c in state.score_log):
        return
    for rule in rnd.world.world_rules:
        if rule.on != "belief" or fact not in rule.believes:
            continue
        if all(believes(state, listener, f) for f in rule.believes if f != fact):
            rnd.log("clue", listener=listener, rule=rule.id, speaker=speaker, fact=fact)
            appraise(rnd, listener, Detector.CLUE, speaker, cause=fact)
            return


def _exposed(rnd: Round, who: str, fact: str) -> bool:
    exposing = rnd.world.facts[fact].exposed_by
    return bool(exposing) and all(believes(rnd.state, who, f) for f in exposing)


def _expose(rnd: Round, who: str, claim: Claim) -> None:
    claim.exposed = True
    claim.stance = "doubted"
    rnd.log("contradiction", npc=who, fact=claim.fact, speaker=claim.speaker,
            exposed_by=rnd.world.facts[claim.fact].exposed_by)
    if believes(rnd.state, who, claim.fact):
        doubt(rnd, who, claim.fact, "exposed")
    else:
        rnd.state.characters[who].beliefs[claim.fact] = Belief(
            stance="doubted", source=claim.speaker, strong=False, speakers=[claim.speaker], since=rnd.number)
    appraise(rnd, who, Detector.CONTRADICTION, claim.speaker, cause=None)
    _discredit(rnd, who, claim.speaker)


def _discredit(rnd: Round, who: str, liar: str) -> None:
    """Accusations that rest only on an exposed liar's word fall with the lie."""
    for fact, definition in rnd.world.facts.items():
        if definition.kind != FactKind.ACCUSATION or not believes(rnd.state, who, fact):
            continue
        strong, speakers = accusation_support(rnd, who, fact)
        if not strong and speakers <= {liar}:
            doubt(rnd, who, fact, f"only {liar} said it, and {liar} lied")


def check_contradictions(rnd: Round, who: str) -> None:
    """Earlier claims to `who` that its beliefs now expose."""
    for claim in rnd.state.characters[who].claims:
        if not claim.exposed and _exposed(rnd, who, claim.fact):
            _expose(rnd, who, claim)


def judge_claim(rnd: Round, listener: str, claim_id: str, verdict: str) -> None:
    """Apply an NPC's believe/doubt for one pending claim. Contradiction already won if it applied."""
    claim = next((c for c in rnd.state.characters[listener].claims if c.id == claim_id), None)
    if claim is None or claim.stance != "pending":
        return
    if verdict == "believe":
        claim.stance = "believed"
        _clue_credit(rnd, listener, claim.speaker, claim.fact)
        believe(rnd, listener, claim.fact, claim.speaker)
    else:
        claim.stance = "doubted"
        if believes(rnd.state, listener, claim.fact):
            # D53: the fact stays believed; only this speaker's word is not counted as support.
            rnd.log("support_refused", who=listener, fact=claim.fact, speaker=claim.speaker)
        else:
            rnd.log("belief", who=listener, fact=claim.fact, stance="doubt", reason="judgment")


def pending_claims(state: SocialState, npc: str) -> list[Claim]:
    return [c for c in state.characters[npc].claims if c.stance == "pending"]


def moods_of(rnd: Round, who: str) -> list[str]:
    """The world's moods `who` is in right now (D40)."""
    moods = rnd.world.rules.moods
    return [s.name for s in rnd.state.characters[who].statuses if s.name in moods]


def in_mood(rnd: Round, who: str, keeps_guarded: bool | None = None) -> bool:
    return any(keeps_guarded is None or rnd.world.rules.moods[m].keeps_guarded == keeps_guarded
               for m in moods_of(rnd, who))


def calm(rnd: Round, listener: str, speaker: str) -> None:
    """A persuasion that landed, said calmly or kindly, ends a mood when the listener feels the right way
    toward the speaker (the mood's `calmed_by`)."""
    attitude = label(rnd.world, rnd.state, listener, speaker)
    me = rnd.state.characters[listener]
    for mood in moods_of(rnd, listener):
        if attitude in rnd.world.rules.moods[mood].calmed_by:
            me.statuses = [s for s in me.statuses if s.name != mood]
            rnd.log("calmed", who=listener, mood=mood, by=speaker, attitude=attitude)


def persuasion_roll(rnd: Round, speaker: str, listener: str, asked: bool = True) -> bool:
    """d20 + charisma vs the difficulty for the listener's attitude toward the speaker.

    `asked`: the speaker named this listener. Only then can a landed persuasion open the listener's guarded
    facts to the speaker (D19); a shout that lands still makes its claims sound believable."""
    world = rnd.world
    if (speaker, listener) in rnd.rolled:
        # Review T1: one roll per speaker and listener per round. Several lines to the same person in one
        # message do not buy more tries; later lines reuse the first result.
        success = rnd.rolled[(speaker, listener)]
        rnd.log("persuasion", speaker=speaker, listener=listener, already_rolled=True, success=success)
        if success and asked:
            rnd.persuaded_by.setdefault(listener, set()).add(speaker)
        return success
    attitude = label(world, rnd.state, listener, speaker) if listener != world.player_id else "trustful"
    dc = world.rules.persuasion_dc.get(attitude, max(world.rules.persuasion_dc.values()))
    roll = rnd.dice.roll(world.rules.persuasion_die)
    rnd.rolls.append(roll)
    bonus = world.characters[speaker].charisma
    success = roll + bonus >= dc
    rnd.rolled[(speaker, listener)] = success
    rnd.log("persuasion", speaker=speaker, listener=listener, roll=roll, bonus=bonus, dc=dc, attitude=attitude,
            success=success)
    if speaker == world.player_id:
        sign = "+" if bonus >= 0 else "-"
        rnd.notice("roll", f"Persuasion on {rnd.name(listener)}: d20 {roll} {sign} {abs(bonus)} "
                           f"vs a {attitude} listener: {'it lands' if success else 'it does not land'}.")
    if success:
        rnd.persuaded.add(listener)
        if asked:
            rnd.persuaded_by.setdefault(listener, set()).add(speaker)
    return success
