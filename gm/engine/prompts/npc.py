"""One NPC's turn, and the witness call: what a character makes of what it perceived when it got no
turn. Both judge from the same view (`judgment.JudgmentView`, D54)."""

import json

from gm.engine.models.world import HandleType
from gm.engine.prompts.judgment import JUDGING_RULES, JudgmentView, card_lines, judgment_table
from gm.engine.prompts.views import (
    accusations,
    facts_held,
    guarded_view,
    handles,
    held,
    in_earshot,
    joined,
    menu_docs,
    people,
    people_here,
    voice_docs,
)
from gm.engine.rules.commands import check, menu
from gm.engine.rules.grid import area_of
from gm.engine.rules.handover import handover_problem
from gm.engine.rules.hearing import talking_with
from gm.engine.rules.round import Round
from gm.engine.rules.speech import guarded, spoken_guarded
from gm.engine.rules.steps import (
    after_walk,
    default_audience,
    dry_run,
    plan_reply,
    reply_heard,
    unheard_words,
    walk_target,
)

NPC_VERSION = "npc-10.1"
WITNESS_VERSION = "witness-8.0"


def npc_system(rnd: Round, npc: str) -> str:
    world = rnd.world
    d = world.characters[npc]
    card = d.card
    assert card is not None
    behaviour = "\n".join(f"- {k}: {v}" for k, v in card.behaviour.items())
    return f"""You play {d.name} in a tense, cozy-dark fairy-tale mystery. Stay in character. You only know
what your briefing tells you.

WHO YOU ARE
Appearance: {card.appearance}
Backstory: {card.backstory}
Goal: {card.goal}
Secret: {card.secret or "(none)"}
Temperament: {card.temperament}
Speech: {card.speech}
How you treat someone, by your attitude toward them:
{behaviour}

YOUR COMMANDS (parameter types in brackets)
{menu_docs(rnd, npc, skip=world.rules.speech_command)}

JUDGMENTS you may make (only these names; "toward" is the character it is about):
{judgment_table(world, npc)}

Reply with one JSON object:
{{"intent": "<what you want from this turn, under 15 words; private, no one hears it>",
  "move": "<where to walk first, or null>", "command": "<one command, or null>", "params": {{...}},
  "words": "<what you say aloud, one to three sentences, or null>",
  "to": ["<ids of whom you speak to>"] or "everyone" or null,
  "volume": "whisper|talk|shout (null: talk)",
  "gesture": "<how you look as you act: a look, a posture, a small motion, third person, starting with a verb
              (\"wipes the mug\"); what you do to people and things is your move and command; or null>",
  "facts": [{{"id": "<id from FACTS YOU CAN SHARE>", "quote": "<the exact words in your line that state it>"}}],
  "persuade": true|false,
  "manner": "calm|friendly|evasive|threatening|violent",
  "beliefs": {{"<claim id>": "believe"|"doubt"}}, "judgments": [{{"category": "...", "toward": "..."}}]}}

Rules:
- Doing nothing is fine: all fields null or empty.
- Speaking is not a command: what you say goes in "words", and whom you say it to in "to" (ids, or
  "everyone" for all who hear you). With "to" null, your words go to whoever YOUR WORDS GO TO names; the
  person you walk up to, or do something to, becomes that one. Words beside a command are said as you do it.
- Your voice carries as far as its volume: {voice_docs(world)} Anyone who hears your words knows them,
  whoever you said them to.
{JUDGING_RULES}
- Use only what you know. Others know only what PEOPLE shows them and what they were told: never act as if
  someone knows more, or as if an item does something you were not told it does.
- Things you keep to yourself stay hidden in your words AND your gesture: no glances, pauses or hints that
  point to them. Your secret shows only as your card says.
- Act from your attitudes: they are how you feel; never mention them as words like "score".
- Never state a fact you do not hold. Never reveal your secret unless your card says you would.
- List a fact only with a quote: the exact words of your line that state it. A hint states nothing; if you
  cannot quote words that state it, leave it out. A fact whose quote is not in your words is not heard.
- Use ids exactly as listed. Never invent names, items or facts."""


def npc_user(rnd: Round, npc: str, why: str, detail: str, addressed_by: str | None = None) -> str:
    world, state = rnd.world, rnd.state
    me = state.characters[npc]
    beliefs = facts_held(rnd, npc)
    mind = JudgmentView(rnd, npc)  # D54: the same view a witness call judges from
    guards = guarded_view(rnd, npc)
    kept = [f for f, people in guards.items() if not people]
    careful = {f: people for f, people in guards.items() if people}
    shareable = [f["id"] for f in beliefs if f["id"] not in kept] + [a["id"] for a in accusations(world)]
    clock = world.clock[rnd.number - 1] if 0 < rnd.number <= len(world.clock) else ""
    parts = [
        f"ROUND {rnd.number} of {world.rules.max_turns}. {clock}",
        f"WHY YOU ACT NOW: {why}: {detail}",
        *last_turn_lines(me),
        f"YOU ARE IN: {area_of(world, state, npc)}" + (" (you are detained: you cannot move)" if any(
            s.name == "detained" for s in me.statuses) else ""),
        "PEOPLE: " + json.dumps(people(rnd, npc)),
        "YOU HOLD: " + json.dumps(held(rnd, npc)),
        *mind.mind_lines(),
        *standoff_lines(rnd, npc),
        *mind.memory_lines(),
        "TALKING WITH: " + json.dumps(talking_with(rnd, npc)),
        # D53: the engine's default listener, stated, so the agent never has to work out the rule behind it.
        'YOUR WORDS GO TO (when "to" is null): ' + default_listener(rnd, npc, addressed_by),
        "WITHIN EARSHOT OF YOUR ORDINARY VOICE: " + json.dumps(in_earshot(rnd, npc)),
        "FACTS YOU CAN SHARE: " + json.dumps(shareable),
        *([f"FACTS YOU KEEP TO YOURSELF FOR NOW (do not say or hint at them): {json.dumps(kept)}"] if kept else []),
        *(["GUARDED FACTS (say each only where no one but these people can hear it): "
           + json.dumps(careful)] if careful else []),
        "HANDLES: " + json.dumps(handles(rnd)),
    ]
    return "\n".join(parts)


def last_turn_lines(me) -> list[str]:
    """The NPC's own last turn and what came of it (D53): what it meant is its own private note."""
    last = me.last_turn
    if last is None:
        return []
    meant = f"you meant: {last.intent}. " if last.intent else ""
    return [f"YOUR LAST TURN (round {last.round}): {meant}What happened: {last.result}."]


def default_listener(rnd: Round, npc: str, addressed_by: str | None) -> str:
    """Whom words with no "to" would reach before any walk or deed, in the briefing's words (D53)."""
    listeners = default_audience(rnd, npc, addressed_by)
    if listeners:
        return json.dumps(listeners)
    return "no one yet: name whom you speak to"


def standoff_lines(rnd: Round, npc: str) -> list[str]:
    """What the engine allows right now, as words: whom the NPC holds at gunpoint, and if shoot is legal."""
    lines = []
    for status in rnd.state.characters[npc].statuses:
        if status.name != "standoff" or status.target is None:
            continue
        ready = check(rnd, npc, "shoot", {"target": status.target}).ok if "shoot" in menu(rnd, npc) else False
        target = rnd.state.characters[status.target]
        held = [s.name.replace("_", " ") for s in target.statuses if s.name == "held_still"]
        lines.append(f"YOUR RIFLE IS RAISED AT {rnd.name(status.target)}: "
                     + ("shoot is possible now. " if ready else "you cannot shoot yet. ")
                     + (f"They are {' and '.join(held)}." if held else "They are free to dodge."))
    return lines


def possible_deed(rnd: Round, npc: str, reply, addressed_by: str | None) -> str | None:
    """The reply's deed, if the engine would allow it on its own from where the walk ends."""
    walked = after_walk(rnd, npc, walk_target(reply))
    plan = plan_reply(walked, npc, reply, addressed_by)
    return plan.deed if plan.deed and check(walked, npc, plan.deed, plan.deed_params).ok else None


def check_npc(rnd: Round, npc: str, addressed_by: str | None = None):
    world = rnd.world
    verbs = set(menu(rnd, npc))
    guards = guarded_view(rnd, npc)
    kept = {f for f, people in guards.items() if not people}
    shareable = {f["id"] for f in facts_held(rnd, npc)} - kept | {a["id"] for a in accusations(world)}
    mind = JudgmentView(rnd, npc)

    warned: list[bool] = []  # D32: the missing-audience note is sent once; a second miss costs the words only

    def check(reply) -> str | None:
        """Every problem with the reply at once (D53), so one retry can fix them all."""
        return joined(problems(reply))

    def problems(reply) -> list[str]:
        found: list[str] = []
        if reply.command is not None and reply.command not in verbs:
            found.append(f"command {reply.command!r} is not one of yours ({sorted(verbs)})")
        for to in (reply.to, reply.params.get("to")):
            if npc in (to if isinstance(to, list) else [to]):
                found.append('"to" must not include yourself')
                break
        named = reply.to if isinstance(reply.to, list) else [reply.to] if reply.to else []
        strangers = [t for t in named if t != "everyone" and t not in world.characters]
        if strangers:
            found.append(f'"to" names {strangers}, who are not people: use ids from PEOPLE')
        if reply.move and world.handle_type(reply.move) not in (HandleType.CHARACTER, HandleType.FIXTURE,
                                                                 HandleType.AREA):
            found.append(f"move target {reply.move!r} is not a person, fixture or room")
        ids = [f.id for f in reply.facts]
        bad = [f for f in ids if f not in shareable]
        if set(bad) & kept:
            found.append(f"facts {sorted(set(bad) & kept)} are ones you keep to yourself for now: rewrite your "
                         "words without saying or hinting at them")
        elif bad:
            found.append(f"facts {bad} are not in FACTS YOU CAN SHARE")
        found += mind.problems(reply)
        # D32: a gesture is seen by everyone in the room, so it may show a guarded fact only to a room that may
        # hear it.
        present = people_here(rnd, npc)
        shown = [f for f in spoken_guarded(rnd, npc, reply.gesture or "") if guarded(rnd, npc, f, present)]
        if shown:
            found.append(f"your gesture gives away {sorted(shown)}, which you keep to yourself: rewrite the gesture")
        # D46: only a command moves an item; a gesture or a line that hands one over must match one.
        handover = handover_problem(rnd, npc, reply.gesture, reply.words, reply.params if reply.command else None)
        if handover:
            found.append(handover)
        if found and any(p.startswith(('command ', '"to"', "move target")) for p in found):
            return found  # the plan cannot be worked out from a reply that names what is not there
        unspoken = unheard_words(rnd, npc, reply, addressed_by) and not warned
        if unspoken:
            warned.append(True)
            here = people_here(after_walk(rnd, npc, walk_target(reply)), npc)  # D49: where the words are said
            found.append("your words go to no one: no one addressed you and you are talking with no one. Name "
                         f'whom you speak to in "to", from the people here: {here} ("everyone" only if you mean '
                         "the whole room)")
        heard = reply_heard(rnd, npc, reply, addressed_by)
        hearers = [h for h in heard.hearers if h != npc] if heard else []
        said = set(ids) | set(spoken_guarded(rnd, npc, reply.words or ""))
        overheard = sorted(f for f in said if f in guards and guarded(rnd, npc, f, hearers))
        if overheard:
            others = sorted(h for h in hearers if not any(h in guards[f] for f in overheard))
            found.append(f"facts {overheard} are guarded, and {others} would hear these words: they are for "
                         f"{[guards[f] for f in overheard]} alone. Speak where only they can hear (a whisper next "
                         "to them, or away from the others), or rewrite your words without saying or hinting at "
                         "them")
        refused = dry_run(rnd, npc, reply, addressed_by)
        if refused is not None:
            what = "walk there" if refused.verb == "move" else refused.verb
            found.append(f"as things stand you cannot {what}: {refused.message}")
        if heard and heard.unheard:
            found.append(f"{heard.unheard} would not hear a {reply.volume or 'talk'} from where you will stand "
                         f"({voice_docs(world)}): walk closer, raise your voice, or speak to someone else")
        if unspoken or refused is not None or (heard and heard.unheard):
            deed = possible_deed(rnd, npc, reply, addressed_by)
            if deed:
                found[-1] = f"{found[-1].rstrip('.')}. {deed} is still possible"
        return found

    return check


# ====================================================================== witnesses


def witness_system(rnd: Round, npc: str) -> str:
    """One character who perceived something this round but gets no turn (D54): its own call, its own context,
    the same judging rules and card as its turn."""
    world = rnd.world
    card = "\n".join(card_lines(world, npc))
    return f"""You are {world.characters[npc].name}, in a tense, cozy-dark fairy-tale mystery. You do not act now:
you take in what you just saw and heard and decide, inside, what you make of it. You only know what your
briefing tells you.

WHO YOU ARE
{card}

JUDGMENTS you may make (only these names; "toward" is the character it is about):
{judgment_table(world, npc)}

Reply with one JSON object:
{{"beliefs": {{"<claim id>": "believe"|"doubt"}}, "judgments": [{{"category": "...", "toward": "..."}}]}}

Rules:
{JUDGING_RULES}
- Use ids exactly as listed."""


def witness_user(rnd: Round, npc: str) -> str:
    world, state = rnd.world, rnd.state
    clock = world.clock[rnd.number - 1] if 0 < rnd.number <= len(world.clock) else ""
    mind = JudgmentView(rnd, npc)
    return "\n".join([
        f"ROUND {rnd.number} of {world.rules.max_turns}. {clock}",
        f"YOU ARE IN: {area_of(world, state, npc)}",
        "PEOPLE: " + json.dumps(people(rnd, npc)),
        *mind.mind_lines(),
        *mind.memory_lines(),
    ])


def check_witness(rnd: Round, npc: str):
    mind = JudgmentView(rnd, npc)
    return lambda reply: joined(mind.problems(reply))
