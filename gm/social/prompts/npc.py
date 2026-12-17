"""One NPC's turn, and the two small calls about NPCs: what witnesses noticed, and the
one-werewolf choice."""

import json

from gm.models.social import FactKind, HandleType
from gm.social.chronicle import NPC_EARLIER, NPC_NOW, ChronicleView
from gm.social.commands import check, menu
from gm.social.engine import after_walk, dry_run, judgment_categories, reply_heard, unheard_words, walk_target
from gm.social.grid import area_of
from gm.social.handover import handover_problem
from gm.social.hearing import talking_with
from gm.social.prompts.views import (
    accusations,
    claim_row,
    facts_held,
    guarded_view,
    handles,
    held,
    in_earshot,
    menu_docs,
    people,
    people_here,
    voice_docs,
)
from gm.social.round import Round, label, moods_of, pending_claims
from gm.social.speech import guarded, spoken_guarded

NPC_VERSION = "npc-9.2"
WITNESS_VERSION = "witness-7.0"
CHOICE_VERSION = "choice-6.1"


def npc_system(rnd: Round, npc: str) -> str:
    world = rnd.world
    d = world.characters[npc]
    card = d.card
    assert card is not None
    behaviour = "\n".join(f"- {k}: {v}" for k, v in card.behaviour.items())
    table = [a for a in d.appraisal if a.detector.value == "judgment"]
    judgments = "\n".join(f"- {a.category}: {a.note}" for a in table) or "(none)"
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
{menu_docs(rnd, npc)}

JUDGMENTS you may make (only these names; "toward" is the character it is about):
{judgments}

Reply with one JSON object:
{{"intent": "<what you want from this turn, a few words; private, no one hears it>",
  "move": "<where to walk first, or null>", "command": "<one command, or null>", "params": {{...}},
  "words": "<what you say aloud, one to three sentences, or null>",
  "volume": "whisper|talk|shout (null: talk)",
  "gesture": "<what others see you do, third person, starting with a verb (\"wipes the mug\"), or null>",
  "facts": [{{"id": "<id from FACTS YOU CAN SHARE>", "quote": "<the exact words in your line that state it>"}}],
  "persuade": true|false,
  "manner": "calm|friendly|evasive|threatening|violent",
  "beliefs": {{"<claim id>": "believe"|"doubt"}}, "judgments": [{{"category": "...", "toward": "..."}}]}}

Rules:
- Doing nothing is fine: all fields null or empty.
- Words without a command go to whoever addressed you, else the person you walk up to, else whoever you
  are talking with. If none of those (see WHY YOU ACT NOW and TALKING WITH), or to speak to someone else,
  use command "{world.rules.speech_command}" with params {{"to": [ids]}} ("everyone": all who hear you).
  Words with another command are said as you do it.
- Your voice carries as far as its volume: {voice_docs(world)} Anyone who hears your words knows them,
  whoever you said them to.
- Judge every claim in CLAIMS TO JUDGE: believe or doubt, from your knowledge, your attitude toward the
  speaker and how believable it sounds. From someone you are cooperative toward, believe a claim unless it
  contradicts what you know. An accusation with no evidence given and nothing you already know behind it
  deserves doubt, unless you trust the speaker.
- Make a judgment only when one clearly applies, and only from WHAT YOU KNOW or what you perceived; most
  turns none does. Never judge from a guess about what someone secretly is.
- Use only what you know. Others know only what PEOPLE shows them and what they were told: never act as if
  someone knows more, or as if an item does something you were not told it does.
- Things you keep to yourself stay hidden in your words AND your gesture: no glances, pauses or hints that
  point to them. Your secret shows only as your card says.
- Act from your attitudes: they are how you feel; never mention them as words like "score".
- Never state a fact you do not hold. Never reveal your secret unless your card says you would.
- List a fact only with a quote: the exact words of your line that state it. A hint states nothing; if you
  cannot quote words that state it, leave it out. A fact whose quote is not in your words is not heard.
- "beliefs" keys are claim ids from CLAIMS TO JUDGE only (like "c12"), never fact ids.
- Use ids exactly as listed. Never invent names, items or facts."""


def npc_user(rnd: Round, npc: str, why: str, detail: str) -> str:
    world, state = rnd.world, rnd.state
    me = state.characters[npc]
    attitudes = {o: label(world, state, npc, o) for o in me.scores if state.characters[o].alive}
    beliefs = facts_held(rnd, npc)
    told = [{"id": f, "text": world.facts[f].text, "source": f"told by {rnd.name(b.source)}"}
            for f, b in me.beliefs.items() if b.stance == "believed" and world.facts[f].kind == FactKind.ACCUSATION]
    doubted = [world.facts[f].text for f, b in me.beliefs.items() if b.stance == "doubted"]
    claims = []
    for claim in pending_claims(state, npc):
        row = claim_row(rnd, npc, claim)
        if npc in rnd.persuaded:
            row["note"] = "These words sound very believable to you."
        elif label(world, state, npc, claim.speaker) == "cooperative":
            row["note"] = "You trust the one who said it."
        claims.append(row)
    guards = guarded_view(rnd, npc)
    kept = [f for f, people in guards.items() if not people]
    careful = {f: people for f, people in guards.items() if people}
    shareable = [f["id"] for f in beliefs if f["id"] not in kept] + [a["id"] for a in accusations(world)]
    clock = world.clock[rnd.number - 1] if 0 < rnd.number <= len(world.clock) else ""
    parts = [
        f"ROUND {rnd.number} of {world.rules.max_turns}. {clock}",
        f"WHY YOU ACT NOW: {why}: {detail}",
        f"YOU ARE IN: {area_of(world, state, npc)}" + (" (you are detained: you cannot move)" if any(
            s.name == "detained" for s in me.statuses) else ""),
        "PEOPLE: " + json.dumps(people(rnd, npc)),
        "YOU HOLD: " + json.dumps(held(rnd, npc)),
        "YOUR ATTITUDES: " + json.dumps(attitudes),
        *[f"YOU FEEL: {world.rules.moods[m].feeling}" for m in moods_of(rnd, npc)],
        "WHAT YOU KNOW: " + json.dumps(beliefs + told),
        *([f"YOU DOUBT: {json.dumps(doubted)}"] if doubted else []),
        "CLAIMS TO JUDGE (give each id a verdict in beliefs): " + (json.dumps(claims) if claims else "(none)"),
        *standoff_lines(rnd, npc),
        # D44: both from the NPC's own view of the chronicle: only what it witnessed, when it happened.
        "THIS ROUND YOU PERCEIVED: " + json.dumps(ChronicleView(npc, NPC_NOW).texts(rnd)),
        "EARLIER TONIGHT: " + json.dumps(ChronicleView(npc, NPC_EARLIER).texts(rnd, dated=True)),
        "TALKING WITH: " + json.dumps(talking_with(rnd, npc)),
        "WITHIN EARSHOT OF YOUR ORDINARY VOICE: " + json.dumps(in_earshot(rnd, npc)),
        "FACTS YOU CAN SHARE: " + json.dumps(shareable),
        *([f"FACTS YOU KEEP TO YOURSELF FOR NOW (do not say or hint at them): {json.dumps(kept)}"] if kept else []),
        *(["GUARDED FACTS (say each only where no one but these people can hear it): "
           + json.dumps(careful)] if careful else []),
        "HANDLES: " + json.dumps(handles(rnd)),
    ]
    return "\n".join(parts)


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


def check_npc(rnd: Round, npc: str, addressed_by: str | None = None):
    world = rnd.world
    verbs = set(menu(rnd, npc))
    guards = guarded_view(rnd, npc)
    kept = {f for f, people in guards.items() if not people}
    shareable = {f["id"] for f in facts_held(rnd, npc)} - kept | {a["id"] for a in accusations(world)}
    categories = set(judgment_categories(world, npc))

    warned: list[bool] = []  # D32: the missing-audience note is sent once; a second miss costs the words only

    def check(reply) -> str | None:
        if reply.command is not None and reply.command not in verbs:
            return f"command {reply.command!r} is not one of yours ({sorted(verbs)})"
        to = reply.params.get("to")
        if npc in (to if isinstance(to, list) else [to]):
            return "params.to must not include yourself"
        ids = [f.id for f in reply.facts]
        bad = [f for f in ids if f not in shareable]
        if set(bad) & kept:
            return (f"facts {sorted(set(bad) & kept)} are ones you keep to yourself for now: rewrite your words "
                    "without saying or hinting at them")
        if bad:
            return f"facts {bad} are not in FACTS YOU CAN SHARE"
        if unheard_words(rnd, npc, reply, addressed_by) and not warned:
            warned.append(True)
            here = people_here(after_walk(rnd, npc, walk_target(reply)), npc)  # D49: where the words are said
            return ("no one is addressing you and you are talking with no one, so your words reach no one: set "
                    f'"command": "{world.rules.speech_command}" and "params": {{"to": [ids of whom you speak to]}}, '
                    f'from the people here: {here} ("everyone" only if you mean to shout to the room)')
        # D32: a gesture is seen by everyone in the room, so it may show a guarded fact only to a room that may
        # hear it.
        present = people_here(rnd, npc)
        shown = [f for f in spoken_guarded(rnd, npc, reply.gesture or "") if guarded(rnd, npc, f, present)]
        if shown:
            return f"your gesture gives away {sorted(shown)}, which you keep to yourself: rewrite the gesture"
        # D46: only a command moves an item; a gesture or a line that hands one over must match one.
        handover = handover_problem(rnd, npc, reply.gesture, reply.words, reply.params if reply.command else None)
        if handover:
            return handover
        heard = reply_heard(rnd, npc, reply, addressed_by)
        hearers = [h for h in heard.hearers if h != npc] if heard else []
        said = set(ids) | set(spoken_guarded(rnd, npc, reply.words or ""))
        overheard = sorted(f for f in said if f in guards and guarded(rnd, npc, f, hearers))
        if overheard:
            others = sorted(h for h in hearers if not any(h in guards[f] for f in overheard))
            return (f"facts {overheard} are guarded, and {others} would hear these words: they are for "
                    f"{[guards[f] for f in overheard]} alone. Speak where only they can hear (a whisper next to "
                    "them, or away from the others), or rewrite your words without saying or hinting at them")
        unjudged = [c.id for c in pending_claims(rnd.state, npc) if c.id not in reply.beliefs]
        if unjudged:
            return f"beliefs must give a verdict (believe or doubt) for every claim; missing {unjudged}"
        bad_j = [j.category for j in reply.judgments if j.category not in categories]
        if bad_j:
            return f"judgments {bad_j} are not yours ({sorted(categories) or 'none'})"
        if reply.move and world.handle_type(reply.move) not in (HandleType.CHARACTER, HandleType.FIXTURE,
                                                                 HandleType.AREA):
            return f"move target {reply.move!r} is not a person, fixture or room"
        refused = dry_run(rnd, npc, reply, addressed_by)
        if refused is not None:
            what = "walk there" if refused.verb == "move" else refused.verb
            return f"as things stand you cannot {what}: {refused.message}"
        if heard and heard.unheard:
            return (f"{heard.unheard} would not hear a {reply.volume or 'talk'} from where you will stand "
                    f"({voice_docs(world)}): walk closer, raise your voice, or speak to someone else")
        return None
    return check


# ====================================================================== witnesses and the one-werewolf choice


def witness_system() -> str:
    return """You judge, for several characters in a fairy-tale mystery, how each reacts inside to what they
just saw or heard. For each character use only the judgment categories listed for them, and only when one
clearly applies, judged from what they saw and heard, not from a guess about what someone secretly is; most of
the time none does. Also judge each listed claim: believe or doubt. An accusation with no evidence given and
nothing the character already knows behind it deserves doubt, unless the character trusts the speaker.
Reply with one JSON object:
{"judgments": {"<character id>": [{"category": "...", "toward": "<character id>"}]},
 "beliefs": {"<character id>": {"<claim id>": "believe" | "doubt"}}}"""


def witness_user(rnd: Round, witnesses: list[str]) -> str:
    world, state = rnd.world, rnd.state
    rows = []
    for npc in witnesses:
        d = world.characters[npc]
        rows.append({
            "id": npc, "name": d.name, "temperament": d.card.temperament if d.card else "",
            "categories": {a.category: a.note for a in d.appraisal if a.detector.value == "judgment"},
            "attitudes": {o: label(world, state, npc, o) for o in state.characters[npc].scores},
            "saw": rnd.witnesses.get(npc, []) + ChronicleView(npc, NPC_NOW).texts(rnd)[-4:],
            "claims": [claim_row(rnd, npc, c) for c in pending_claims(state, npc)],
        })
    return "CHARACTERS: " + json.dumps(rows)


def choice_user(rnd: Round, npc: str, kept: str, new: str) -> tuple[str, str]:
    world, state = rnd.world, rnd.state
    me = state.characters[npc]
    rows = []
    for fact in (kept, new):
        belief = me.beliefs.get(fact)
        speakers = belief.speakers if belief else []
        rows.append({"id": fact, "claim": world.facts[fact].text,
                     "sources": [f"{rnd.name(s)} (you are {label(world, state, npc, s)} toward them)"
                                 for s in speakers] or ["you worked it out yourself"]})
    system = (f"You are {world.characters[npc].name}. There is only one werewolf. You have come to believe two "
              "different accusations; decide which one you believe. Reply with one JSON object: "
              '{"believe": "<accusation id>"}')
    user = "ACCUSATIONS: " + json.dumps(rows) + "\nWHAT YOU KNOW: " + json.dumps(facts_held(rnd, npc))
    return system, user
