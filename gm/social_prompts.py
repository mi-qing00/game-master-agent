"""Prompts and briefings for a social world. Each briefing is built only from what that actor knows
(principle 5) and shows labels, never numbers (principle 2).

Static parts (the system prompt: card, menu, judgment table, reply format) stay identical between
calls so the provider can cache the prefix; the changing part goes last and stays short (C5).
"""

import json
from typing import Any

from gm.commands import menu
from gm.llm import split_quotes
from gm.models.social import FactKind, HandleType, SocialState, SocialWorld
from gm.social import Round, label, pending_claims
from gm.social_engine import judgment_categories
from gm.social_grid import area_of

INTERPRETER_VERSION = "interpreter-6.1"
NPC_VERSION = "npc-6.1"
WITNESS_VERSION = "witness-6.1"
CHOICE_VERSION = "choice-6.1"
NARRATOR_VERSION = "narrator-6.1"

MANNERS = ("calm: plain, neutral. friendly: warm, kind, polite, offering. evasive: dodging, vague, hiding something. "
           "threatening: menacing, intimidating, ordering with force. violent: hitting, grabbing, tying, attacking.")


def menu_docs(rnd: Round, actor: str) -> str:
    lines = []
    for verb, command in menu(rnd, actor).items():
        params = ", ".join(f"{name}: {kind.value}" for name, kind in command.params.items()) or "none"
        lines.append(f"- {verb}({params}): {command.description}")
    return "\n".join(lines)


def _people(rnd: Round, viewer: str) -> list[dict[str, Any]]:
    world, state = rnd.world, rnd.state
    mine = area_of(world, state, viewer)
    rows = []
    for name, me in state.characters.items():
        if name == viewer:
            continue
        row: dict[str, Any] = {"id": name, "name": world.characters[name].name, "room": area_of(world, state, name)}
        if not me.alive:
            row["dead"] = True
        if row["room"] == mine:
            card = world.characters[name].card
            row["looks"] = card.appearance if card else world.characters[name].inspect
            visible = [i for i, h in state.holders.items() if h == name and world.items[i].visible]
            row["holding"] = visible
            names = {s.name for s in me.statuses}
            shown = [STATUS_WORDS.get(s.name, s.name.replace("_", " ")) + (f" at {s.target}" if s.target else "")
                     for s in me.statuses if not (s.name == "detained" and "held_still" in names)]
            if shown:
                row["status"] = shown
        rows.append(row)
    return rows


# How a status reads to a model: being made to stay put is not the same as being unable to dodge (D19).
STATUS_WORDS = {
    "detained": "detained (cannot move away, but still quick enough to dodge)",
    "held_still": "held still (tied down: cannot dodge)",
    "climbing": "climbing the stairs (slowed: cannot dodge)",
    "standoff": "rifle raised",
}


def _held(rnd: Round, who: str) -> list[str]:
    return [i for i, h in rnd.state.holders.items() if h == who]


def facts_held(rnd: Round, who: str) -> list[dict[str, str]]:
    world = rnd.world
    rows = []
    for fact, belief in rnd.state.characters[who].beliefs.items():
        if belief.stance != "believed" or world.facts[fact].kind == FactKind.ACCUSATION:
            continue
        source = {"self": "you know it", "seen": "you saw it", "inspect": "you saw it",
                  "rule": "you worked it out"}.get(belief.source, f"told by {rnd.name(belief.source)}")
        rows.append({"id": fact, "text": world.facts[fact].text, "source": source})
    return rows


def _present(rnd: Round, npc: str) -> list[str]:
    state = rnd.state
    here = area_of(rnd.world, state, npc)
    return [c for c, st in state.characters.items() if c != npc and st.alive and area_of(rnd.world, state, c) == here]


def guarded_view(rnd: Round, npc: str) -> dict[str, list[str]]:
    """For each guarded fact the NPC holds: the people here it would tell (D19).

    Saying a guarded fact in words while the engine drops it from the facts list would still leak it to the
    player, so the NPC is shown whom it may tell, and a reply that tells anyone else is sent back."""
    from gm.conversations import may_tell

    present = _present(rnd, npc)
    guards = rnd.world.characters[npc].guarded
    return {f["id"]: may_tell(rnd, npc, f["id"], present) for f in facts_held(rnd, npc) if f["id"] in guards}


def kept_facts(rnd: Round, npc: str) -> list[str]:
    """Guarded facts the NPC can tell nobody here right now."""
    return [f for f, people in guarded_view(rnd, npc).items() if not people]


def told_by_reply(rnd: Round, npc: str, reply, addressed_by: str | None) -> list[str]:
    """Whom the reply's words would tell, the way the engine will apply them."""
    from gm.conversations import is_shout
    from gm.social_engine import default_audience

    present = _present(rnd, npc)
    if reply.command not in (None, "talk") or not (reply.words or reply.command == "talk"):
        return []
    to = reply.params.get("to") or default_audience(rnd, npc, addressed_by)
    if is_shout(to):
        return present
    named = [t for t in (to if isinstance(to, list) else [to]) if t in present]
    return named or present


def accusations(world: SocialWorld) -> list[dict[str, str]]:
    return [{"id": f, "text": d.text.replace(" (true)", "")} for f, d in world.facts.items()
            if d.kind == FactKind.ACCUSATION]


def _handles(rnd: Round) -> dict[str, list[str]]:
    world = rnd.world
    return {"characters": list(world.characters), "fixtures": list(world.fixtures),
            "items": [i for i in world.items if i in rnd.state.holders], "rooms": list(world.areas) + ["home"]}


# ====================================================================== interpreter


def interpreter_system(rnd: Round) -> str:
    world = rnd.world
    player = world.player_id
    return f"""You read what the player of a text game typed and turn it into game actions. The player is
{world.characters[player].name}. You never write story or decide outcomes: the engine checks every action and
another writer narrates.

Reply with one JSON object:
{{"kind": "act" | "question" | "clarify" | "decline",
  "intent": "<few words>",
  "move": "<where to walk first, or null>",
  "command": "<one command from the menu, or null>",
  "params": {{...the command's parameters...}},
  "facts": ["<fact ids the player's words convey>"],
  "persuade": true | false,
  "manner": "calm" | "friendly" | "evasive" | "threatening" | "violent",
  "question": "<only for clarify>", "reason": "<only for decline>"}}

The player's commands (parameter types in brackets):
{menu_docs(rnd, player)}

Types: character, item, fixture and place take one id from HANDLES (place: a character, fixture, room or
"home"); audience is a list of character ids or the word "everyone" (a shout to the whole room); text is the
player's own words.

How to read a message:
1. One message is one round: at most one move plus one command. "Walk to the hunter and tell him..." is
   move "hunter" + talk. If the target is not next to the player and the command needs that (give, use,
   detain), put the target in move. Talking only needs the same room.
2. Words the player says aloud (SPOKEN ALOUD, or anything addressed to a person) are talk: copy her words
   exactly into params.words. "to" is who she names, else the person she is talking with, else everyone
   nearby she clearly addresses. Shouting or announcing to the room: "to": "everyone".
3. facts: list the ids from FACTS YOU HOLD that her words convey, paraphrase included; several are fine.
   Accusations are always available: "I think the woodcutter is the wolf" carries a_woodcutter_is_werewolf,
   even as a guess. If her words convey nothing on those lists (a feeling, a bluff, a question), facts is [].
   Reporting what she saw or was told counts: "he flinched from the silver" carries the flinch fact, "the
   innkeeper says his hand was bloody" carries the bleeding-hand fact. Never list a fact she does not hold.
4. persuade: true when she is trying to convince someone or get them to act.
5. manner: the objective tone of the message, not a verdict on it.
6. A question for the game master (what can I do? who is here?) is kind "question" with no command.
   Clarify only when two clearly different actions fit. Decline what no command can do (magic, leaving the
   inn, attacking: she is unarmed); a violent attempt is still declined, with manner "violent". Words
   clearly said to a person are talk even when they leave something vague ("help me stop him!").
7. Use ids exactly as in HANDLES. Never invent a name, item or fact."""


def interpreter_user(rnd: Round, player_input: str) -> str:
    world, state = rnd.world, rnd.state
    player = world.player_id
    spoken, rest = split_quotes(player_input)
    conversation = next((c.participants for c in state.conversations if player in c.participants), [])
    view = {
        "you are in": area_of(world, state, player),
        "people": _people(rnd, player),
        "fixtures here": [f for f in world.fixtures if area_of(world, state, f) == area_of(world, state, player)],
        "you hold": _held(rnd, player),
        "talking with": [c for c in conversation if c != player],
    }
    parts = [f"TURN {rnd.number}", f"PLAYER: {player_input}"]
    if spoken:
        parts += [f"SPOKEN ALOUD: {json.dumps(spoken)}", f"OTHER WORDS: {rest or '(none)'}"]
    parts += ["STATE: " + json.dumps(view), "FACTS YOU HOLD: " + json.dumps(facts_held(rnd, player)),
              "ACCUSATIONS (always shareable): " + json.dumps(accusations(world)),
              "HANDLES: " + json.dumps(_handles(rnd)),
              "RECENT MESSAGES: " + json.dumps(state.recent[-3:])]
    return "\n".join(parts)


def check_interpreter(rnd: Round):
    world = rnd.world
    player = world.player_id
    verbs = set(menu(rnd, player))
    held = {f["id"] for f in facts_held(rnd, player)} | {a["id"] for a in accusations(world)}

    def check(reply) -> str | None:
        if reply.kind != "act":
            return None
        if reply.command is not None and reply.command not in verbs:
            return f"command {reply.command!r} is not on the menu ({sorted(verbs)})"
        unknown = [f for f in reply.facts if f not in held]
        if unknown:
            return f"facts {unknown} are not in FACTS YOU HOLD or ACCUSATIONS"
        if reply.move and world.handle_type(reply.move) is None and reply.move != "home":
            return f"move target {reply.move!r} is not in HANDLES"
        if reply.command is None and reply.move is None:
            return "kind act needs a move or a command"
        return None
    return check


# ====================================================================== NPC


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
{{"move": "<where to walk first, or null>", "command": "<one command, or null>", "params": {{...}},
  "words": "<what you say aloud, one to three sentences, or null>", "gesture": "<body language, or null>",
  "facts": ["<ids from FACTS YOU CAN SHARE that your words convey>"], "persuade": true|false,
  "manner": "calm|friendly|evasive|threatening|violent",
  "beliefs": {{"<claim id>": "believe"|"doubt"}}, "judgments": [{{"category": "...", "toward": "..."}}]}}

Rules:
- Doing nothing is fine: all fields null or empty.
- Words without a command are spoken to whoever addressed you. To speak to someone else, or to everyone,
  use command "talk" with params {{"to": [ids] or "everyone"}}.
- Judge every claim in CLAIMS TO JUDGE: believe or doubt, from your knowledge, your attitude toward the
  speaker and how believable it sounds.
- Act from your attitudes: they are how you feel; never mention them as words like "score".
- Never state a fact you do not hold. Never reveal your secret unless your card says you would.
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
        row = {"id": claim.id, "claim": world.facts[claim.fact].text, "from": rnd.name(claim.speaker)}
        if npc in rnd.persuaded:
            row["note"] = "These words sound very believable to you."
        claims.append(row)
    guards = guarded_view(rnd, npc)
    kept = [f for f, people in guards.items() if not people]
    careful = {f: people for f, people in guards.items() if people}
    shareable = [f["id"] for f in beliefs if f["id"] not in kept] + [a["id"] for a in accusations(world)]
    conversation = next((c.participants for c in state.conversations if npc in c.participants), [])
    clock = world.clock[rnd.number - 1] if 0 < rnd.number <= len(world.clock) else ""
    parts = [
        f"ROUND {rnd.number} of {world.rules.max_turns}. {clock}",
        f"WHY YOU ACT NOW: {why}: {detail}",
        f"YOU ARE IN: {area_of(world, state, npc)}" + (" (you are detained: you cannot move)" if any(
            s.name == "detained" for s in me.statuses) else ""),
        "PEOPLE: " + json.dumps(_people(rnd, npc)),
        "YOU HOLD: " + json.dumps(_held(rnd, npc)),
        "YOUR ATTITUDES: " + json.dumps(attitudes),
        "WHAT YOU KNOW: " + json.dumps(beliefs + told),
        *([f"YOU DOUBT: {json.dumps(doubted)}"] if doubted else []),
        "CLAIMS TO JUDGE (give each id a verdict in beliefs): " + (json.dumps(claims) if claims else "(none)"),
        *standoff_lines(rnd, npc),
        "THIS ROUND YOU PERCEIVED: " + json.dumps(rnd.perceived.get(npc, [])),
        "RECENT MEMORY: " + json.dumps([m.text for m in me.memory[-8:]]),
        "IN CONVERSATION WITH: " + json.dumps([c for c in conversation if c != npc]),
        "FACTS YOU CAN SHARE: " + json.dumps(shareable),
        *([f"FACTS YOU KEEP TO YOURSELF FOR NOW (do not say or hint at them): {json.dumps(kept)}"] if kept else []),
        *(["GUARDED FACTS (say each only to these people, naming only them in \"to\"; never to anyone else): "
           + json.dumps(careful)] if careful else []),
        "HANDLES: " + json.dumps(_handles(rnd)),
    ]
    return "\n".join(parts)


def standoff_lines(rnd: Round, npc: str) -> list[str]:
    """What the engine allows right now, as words: whom the NPC holds at gunpoint, and if shoot is legal."""
    from gm.commands import check

    lines = []
    for status in rnd.state.characters[npc].statuses:
        if status.name != "standoff" or status.target is None:
            continue
        ready = check(rnd, npc, "shoot", {"target": status.target}).ok if "shoot" in menu(rnd, npc) else False
        target = rnd.state.characters[status.target]
        held = [s.name.replace("_", " ") for s in target.statuses if s.name in ("held_still", "climbing")]
        lines.append(f"YOUR RIFLE IS RAISED AT {rnd.name(status.target)}: "
                     + ("shoot is possible now. " if ready else "you cannot shoot yet. ")
                     + (f"They are {' and '.join(held)}." if held else "They are free to dodge."))
    return lines


def check_npc(rnd: Round, npc: str, addressed_by: str | None = None):
    from gm.conversations import guarded, spoken_guarded

    world = rnd.world
    verbs = set(menu(rnd, npc))
    guards = guarded_view(rnd, npc)
    kept = {f for f, people in guards.items() if not people}
    shareable = {f["id"] for f in facts_held(rnd, npc)} - kept | {a["id"] for a in accusations(world)}
    categories = set(judgment_categories(world, npc))

    def check(reply) -> str | None:
        if reply.command is not None and reply.command not in verbs:
            return f"command {reply.command!r} is not one of yours ({sorted(verbs)})"
        bad = [f for f in reply.facts if f not in shareable]
        if set(bad) & kept:
            return (f"facts {sorted(set(bad) & kept)} are ones you keep to yourself for now: rewrite your words "
                    "without saying or hinting at them")
        if bad:
            return f"facts {bad} are not in FACTS YOU CAN SHARE"
        told = told_by_reply(rnd, npc, reply, addressed_by)
        said = set(reply.facts) | set(spoken_guarded(rnd, npc, reply.words or ""))
        overheard = sorted(f for f in said if f in guards and guarded(rnd, npc, f, told))
        if overheard:
            return (f"facts {overheard} are guarded: say them only to {[guards[f] for f in overheard]}, naming only "
                    "them in params.to with command talk, or rewrite your words without saying or hinting at them")
        unjudged = [c.id for c in pending_claims(rnd.state, npc) if c.id not in reply.beliefs]
        if unjudged:
            return f"beliefs must give a verdict (believe or doubt) for every claim; missing {unjudged}"
        bad_j = [j.category for j in reply.judgments if j.category not in categories]
        if bad_j:
            return f"judgments {bad_j} are not yours ({sorted(categories) or 'none'})"
        if reply.move and world.handle_type(reply.move) not in (HandleType.CHARACTER, HandleType.FIXTURE,
                                                                 HandleType.AREA):
            return f"move target {reply.move!r} is not a person, fixture or room"
        return None
    return check


# ====================================================================== witnesses and the one-werewolf choice


def witness_system() -> str:
    return """You judge, for several characters in a fairy-tale mystery, how each reacts inside to what they
just saw or heard. For each character use only the judgment categories listed for them, and only when one
clearly applies; most of the time none does. Also judge each listed claim: believe or doubt.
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
            "saw": rnd.witnesses.get(npc, []) + rnd.perceived.get(npc, [])[-4:],
            "claims": [{"id": c.id, "claim": world.facts[c.fact].text, "from": rnd.name(c.speaker)}
                       for c in pending_claims(state, npc)],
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


# ====================================================================== narrator


def narrator_system(world: SocialWorld) -> str:
    lore = "\n".join(f"- {line}" for line in world.lore)
    return f"""You narrate a text game for the player, in second person, as she experiences it.
World: {world.title}.
{lore}

Each message gives WHAT THE PLAYER DID, WHAT SHE PERCEIVED this round (engine facts), the LINES she heard
(quote them exactly, with their gestures), the SCENE around her, and the moon's progress.

Rules:
1. Two to five sentences. Paint the moment; keep the menace and the warmth.
2. Quote only the LINES, word for word. Nobody else speaks. Never put words in the player's mouth beyond
   PLAYER SAID.
3. Never invent people, items, wounds or events. Never state a hidden truth: who the werewolf is, or anything
   not in what she perceived. Describe what people do, not what they secretly are.
4. Do not restate dice rolls or system notices; show their outcome.
5. If PLAYER INTENT is a question for the game master, answer it plainly from the SCENE.
Reply with the narration only."""


def narrator_user(rnd: Round, player_input: str, intent: str | None, lines: list[dict[str, Any]],
                  ending_text: str | None) -> str:
    world, state = rnd.world, rnd.state
    player = world.player_id
    clock = world.clock[rnd.number - 1] if 0 < rnd.number <= len(world.clock) else ""
    heard = [{"speaker": rnd.name(line["speaker"]), "words": line["words"], "gesture": line.get("gesture"),
              "to": "everyone" if line["shout"] else [rnd.name(t) for t in line["to"]]}
             for line in lines]
    scene = {"room": area_of(world, state, player), "people": _people(rnd, player),
             "fixtures": {f: world.fixtures[f].description for f in world.fixtures
                          if area_of(world, state, f) == area_of(world, state, player)}}
    return "\n\n".join([
        f"PLAYER SAID: {player_input}",
        *([f"PLAYER INTENT: {intent}"] if intent else []),
        "WHAT SHE PERCEIVED: " + json.dumps(rnd.perceived.get(player, []) + [n["text"] for n in rnd.notices]),
        "LINES: " + (json.dumps(heard) if heard else "(nobody spoke)"),
        "SCENE: " + json.dumps(scene),
        f"MOON: {clock}",
        *([f"THE NIGHT ENDS: {ending_text}"] if ending_text else []),
    ])


def lines_heard(rnd: Round, viewer: str) -> list[dict[str, Any]]:
    """Lines the viewer heard (participant) or saw as a gesture in her room."""
    world, state = rnd.world, rnd.state
    out = []
    for line in rnd.lines:
        if line["speaker"] == viewer or viewer in line["listeners"]:
            out.append(line)
        elif not line["words"] and area_of(world, state, line["speaker"]) == area_of(world, state, viewer):
            out.append(line)
    return out


def attitude_words(world: SocialWorld, state: SocialState) -> dict[str, str]:
    """For /state: how each NPC seems toward the player, in words (never scores)."""
    player = world.player_id
    return {world.characters[n].name: label(world, state, n, player) for n in state.characters
            if n != player and state.characters[n].alive}
