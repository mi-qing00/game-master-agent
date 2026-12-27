"""The interpreter: reads the player's message into spoken lines and at most one deed (D28)."""

import json
import re
from typing import NamedTuple

from gm.engine.models.world import HandleType
from gm.engine.prompts.views import (
    accusations,
    facts_held,
    handles,
    held,
    in_earshot,
    joined,
    layout,
    menu_docs,
    people,
    voice_docs,
)
from gm.engine.rules import commands
from gm.engine.rules.commands import menu
from gm.engine.rules.grid import area_of, people_in
from gm.engine.rules.hearing import talking_with
from gm.engine.rules.round import Round
from gm.engine.rules.speech import EVERYONE, is_everyone
from gm.engine.rules.steps import OUT_OF_EARSHOT, Refusal, refusal, says_it, walk_target

INTERPRETER_VERSION = "interpreter-13.3"

QUOTED = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')


def split_quotes(text: str) -> tuple[list[str], str]:
    """'show him the gold. "is this enough"' -> (["is this enough"], "show him the gold."). Done in code so
    the interpreter never has to decide whether words in quotes were spoken: they always were."""
    spoken = [(a or b).strip() for a, b in QUOTED.findall(text) if (a or b).strip()]
    rest = " ".join(QUOTED.sub(" ", text).split())
    return spoken, rest


def interpreter_system(rnd: Round) -> str:
    world = rnd.world
    player = world.player_id
    return f"""You read what the player of a text game typed and turn it into game actions. The player is
{world.characters[player].name}. You never write story or decide outcomes: the engine checks every action and
another writer narrates.

Reply with one JSON object:
{{"kind": "act" | "question" | "clarify" | "decline",
  "intent": "<under 15 words>",
  "move": "<where to walk first, or null>",
  "command": "<one deed from the menu, or null>",
  "params": {{...the deed's parameters...}},
  "lines": [{{"to": [<character ids>] or "everyone", "basis": "named" | "answer" | "continues" | "room",
             "volume": "whisper" | "talk" | "shout",
             "words": "<her exact words>",
             "facts": [{{"id": "<fact id>", "quote": "<the exact words in this line that state it>"}}],
             "persuade": true | false,
             "manner": "calm" | "friendly" | "evasive" | "threatening" | "violent"}}],
  "manner": "<the tone of the deed (or of the move or declined attempt); same choices>",
  "question": "<only for clarify>", "reason": "<only for decline>"}}

The player's deeds (parameter types in brackets):
{menu_docs(rnd, player, skip=world.rules.speech_command)}

Types: character, item, fixture and place take one id from HANDLES (place: a character, fixture or
room); audience is a list of character ids or the word "everyone" (everyone who hears her).

How to read a message:
1. One message is one round: at most one move, what she says, and at most one deed. Walking anywhere
   always goes in "move", never in command. If the deed's target is not next to her and the deed needs
   that, put the target in move. Speaking only needs the same room.
2. Everything she says aloud (SPOKEN ALOUD, or words clearly said to a person) goes in "lines", copied
   exactly, one entry per person or group she addresses, in her order. Words to a person are lines even
   when vague ("help me stop him!"). With no deed, command is null.
   If she does something a deed on the menu covers ("tie <person> up", "give <item> to <person>"), command
   is that deed, whether or not she also speaks; her words go in lines beside it, they never replace it.
3. Each line goes to someone for a reason, its "basis":
   "named": she points to them: their name, what they are, or something only they have or do;
   "answer": it responds to what they just said to her (RECENT ROUNDS, "heard"; "spoke to you last");
   "continues": she goes on talking with whom she last spoke to ("you last spoke to", if still here);
   "room": she speaks up to everyone in the room ("to": "everyone").
   "volume" is how she says it: {voice_docs(world)} Whisper when she whispers, murmurs or leans in
   close; shout when she shouts, cries out or calls across the room; otherwise talk. A line only reaches
   the people who hear it, so whom she can reach depends on where she stands ("in earshot")
   A reply to a request or a question is usually an answer to whoever made it. When the words name no
   one and could as well go to different people (one just asked her something, she was talking with
   another), the player has not said: kind "clarify", question "To whom: <the names>?". Never put her own
   id in "to".
4. facts, per line: each fact from FACTS YOU HOLD or ACCUSATIONS that the line states, with "quote": the
   exact words of that line that state it. Paraphrase, vague wording and reported speech count when they
   carry the fact ("somebody came in hurt, I heard" carries a fact about someone arriving hurt). A
   question that asserts ("X, isn't it?") states X. A guess at who is guilty ("I think it's <person>")
   carries that accusation. An open question ("where is she?"), a request ("may I go and see her?"), a
   mere feeling ("I have a bad feeling about <person>") or a bluff states nothing, even when it touches
   the fact's subject: the quote must say the fact itself. Naming the item or person a fact is about
   ("it's for my grandma" about a remedy) does not state what the fact says. Never list a fact she does not hold.
5. persuade, per line: true when she is trying to convince that person or get them to act.
6. manner, per line: the objective tone of that line, not a verdict on it; lines in one message may
   differ (kind to one person, a threat to another). The top-level manner is the tone of the deed alone:
   a threat she speaks while doing something harmless stays on its line, and the deed stays calm. Urgent is
   not threatening: a call for help or a plea to an ally ("Help me hold him!", "Shoot, now!") is calm or
   friendly even during a violent deed; a line is threatening only when it menaces its listener.
7. A question for the game master (what can I do? who is here?) is kind "question" with no deed or lines.
   Clarify only when two clearly different actions fit. Decline what no deed can do (magic, leaving, a
   weapon she does not have); a violent attempt is still declined, with manner "violent".
8. Use ids exactly as in HANDLES. Never invent a name, item or fact."""


def interpreter_user(rnd: Round, player_input: str) -> str:
    world, state = rnd.world, rnd.state
    player = world.player_id
    spoken, rest = split_quotes(player_input)
    view = {
        "you are in": area_of(world, state, player),
        "people": people(rnd, player),
        "fixtures here": {f: world.fixtures[f].description for f in world.fixtures
                          if area_of(world, state, f) == area_of(world, state, player)},
        "your situation": [s.name for s in state.characters[player].statuses],
        "layout": layout(world, state, player),
        "you hold": held(rnd, player),
        "talking with": talking_with(rnd, player),
        "in earshot (talk)": in_earshot(rnd, player),
        "you last spoke to": next((m["spoke_to"] for m in reversed(state.recent) if m.get("spoke_to")), []),
        "spoke to you last": spoke_to_her(rnd),
    }
    parts = [f"TURN {rnd.number}", f"PLAYER: {player_input}"]
    if spoken:
        parts += [f"SPOKEN ALOUD: {json.dumps(spoken)}", f"OTHER WORDS: {rest or '(none)'}"]
    parts += ["STATE: " + json.dumps(view), "FACTS YOU HOLD: " + json.dumps(facts_held(rnd, player)),
              "ACCUSATIONS (always shareable): " + json.dumps(accusations(world)),
              "HANDLES: " + json.dumps(handles(rnd)),
              "RECENT ROUNDS (her messages, and what she heard and saw): " + json.dumps(state.recent[-3:])]
    if state.last_refused is not None:
        parts.append("HER LAST MESSAGE, WHICH WAS NOT CARRIED OUT (nothing in it happened): "
                     + state.last_refused.model_dump_json())
    return "\n".join(parts)


def last_heard(rnd: Round) -> list[dict]:
    """The lines she heard in the last round in which time passed (loop.recap)."""
    return next((m.get("heard", []) for m in reversed(rnd.state.recent) if m.get("time_passed")), [])


def spoke_to_her(rnd: Round) -> list[str]:
    """Who said something to her, or to the room she was in, in the last round: whom she may be answering."""
    here = set(people_here(rnd))
    found = [h["from"] for h in last_heard(rnd) if h["to"] == "everyone" or "you" in h["to"]]
    return [p for p in dict.fromkeys(found) if p in here]


def people_here(rnd: Round) -> list[str]:
    world, state = rnd.world, rnd.state
    return people_in(world, state, area_of(world, state, world.player_id), exclude=world.player_id)


def basis_problem(rnd: Round, line) -> str | None:
    """Does the line's audience fit the reason given for it (D39)? None when it does or no reason is given."""
    state = rnd.state
    names = [n for n in (line.to if isinstance(line.to, list) else [line.to]) if n]
    if line.basis is None:
        return None
    if line.basis == "room":
        return None if is_everyone(line.to) else 'basis "room" goes with "to": "everyone"'
    if is_everyone(line.to):
        return f'"to": "everyone" is a shout to the room: its basis is "room", not "{line.basis}"'
    if line.basis == "named":
        return None  # a name, a title or "the one at the counter": no word match can check a reference
    if line.basis == "answer":
        others = [n for n in names if n not in spoke_to_her(rnd)]
        return (f"basis answer, but {others} said nothing to her last round (spoke to you last: "
                f"{spoke_to_her(rnd)})") if others else None
    last = next((m["spoke_to"] for m in reversed(state.recent) if m.get("spoke_to")), [])
    talking = talking_with(rnd, rnd.world.player_id)
    others = [n for n in names if n not in last and n not in talking]
    return (f"basis continues, but she was not talking with {others} (you last spoke to: {last})"
            if others else None)


class Problem(NamedTuple):
    """One fault in a reading: what the model is told, and what the player is told if it is never mended."""

    for_model: str
    for_player: str


def walk_problem(rnd: Round, reply, refused: Refusal) -> Problem | None:
    """D41, D64: refused with the reading's walk and allowed without it, so the two halves of one reading
    contradict each other (seen: "walk to the innkeeper and pay him" read as a walk to the counter). Sent back
    once. Other refusals are true of the world, and she should hear them."""
    walk, outcome = walk_target(reply), refused.outcome
    if not walk or outcome.verb == "move":
        return None
    stay = {"move": None, **({"command": None, "params": {}} if reply.command == "move" else {})}
    if refusal(rnd, reply.model_copy(update=stay)) is not None:
        return None
    hint = (f"For {reply.command}, move is {refused.reach!r}, the one she must be next to, or empty to let the engine "
            "walk her there" if refused.reach else "Without that walk it is possible: change or drop move")
    return Problem(f"after walking to {walk}, {refused.told} {hint}", refused.told)


def earshot_problem(rnd: Round, refused: Refusal) -> Problem | None:
    """D45: a line named to someone who would not hear it from where she stands after her walk, at the
    volume read. Sent back once, like the walk; if it comes back the same, she is told why."""
    if refused.outcome.reason != OUT_OF_EARSHOT:
        return None
    line = refused.outcome.params
    return Problem(f"line {line['words']!r}: {refused.outcome.out['unheard']} would not hear a {line['volume']} from "
                   f"where she will stand ({voice_docs(rnd.world)}). If she means them to hear, walk her to them "
                   "(move) or read the volume she used", refused.told)


class ReadingCheck:
    """Every problem with a reading at once (D53), so one retry can fix them all. `player_reason` keeps the
    last refused reading's first problem in the player's words, for when the retry is refused too."""

    def __init__(self, rnd: Round) -> None:
        self.rnd = rnd
        self.verbs = set(menu(rnd, rnd.world.player_id))
        self.held = {f["id"] for f in facts_held(rnd, rnd.world.player_id)} | {a["id"] for a in accusations(rnd.world)}
        self.player_reason: str | None = None

    def __call__(self, reply) -> str | None:
        found = self.problems(reply) if reply.kind == "act" else []
        self.player_reason = found[0].for_player if found else None
        return joined([p.for_model for p in found])

    def problems(self, reply) -> list[Problem]:
        slips = [*self._deed_slips(reply), *self._line_slips(reply)]
        found = slips + self._statement_problems(reply, audiences_named=not slips)
        if reply.command == self.rnd.world.rules.speech_command and not reply.lines and not reply.params.get("words"):
            found.append(Problem("put what she says in lines", "it is not clear what you want to say"))
        if reply.command is None and reply.move is None and not reply.lines:
            found.append(Problem("kind act needs a move, lines or a command", "it is not clear what you want to do"))
        if not slips:
            refused = refusal(self.rnd, reply)
            contradiction = refused and (walk_problem(self.rnd, reply, refused) or earshot_problem(self.rnd, refused))
            if contradiction:
                found.append(contradiction)
        return found

    def _deed_slips(self, reply) -> list[Problem]:
        """A deed or a walk that names what does not exist: the plan cannot be worked out from it."""
        rnd, world, player = self.rnd, self.rnd.world, self.rnd.world.player_id
        found = []
        if reply.command is not None and reply.command not in self.verbs:
            found.append(Problem(f"command {reply.command!r} is not on the menu ({sorted(self.verbs)})",
                                 "that is not something you can do here"))
        elif reply.command not in (None, "move", world.rules.speech_command):
            shape = commands.shape_failure(rnd, commands.command_id(rnd, player, reply.command), reply.command,
                                           reply.params)
            if shape:  # D49: a slip of the reading, not a fact of the world
                found.append(Problem(f"params: {shape[1]}",
                                     f"it is not clear who or what you mean to {reply.command.replace('_', ' ')}"))
        elif reply.command == world.rules.speech_command and not reply.lines and reply.params.get("words"):
            said = {"to": reply.params.get("to") or EVERYONE, "words": reply.params["words"]}
            shape = commands.shape_failure(rnd, commands.command_id(rnd, player, reply.command), reply.command, said)
            if shape:
                found.append(Problem(f"params: {shape[1]}", "it is not clear what you want to say, or to whom"))
        found += self._walk_slips(reply)
        return found

    def _walk_slips(self, reply) -> list[Problem]:
        """A walk to nowhere, or to two places: she makes one walk, to a place that exists (D8)."""
        walk, where = walk_target(reply), "it is not clear where you want to go"
        found = []
        if walk and self.rnd.world.handle_type(walk) is None:
            found.append(Problem(f"move target {walk!r} is not in HANDLES", where))
        if reply.command == "move":
            to = reply.params.get("to")
            if not walk:
                found.append(Problem("command move needs a destination: put it in move", where))
            elif to and to != walk:
                found.append(Problem(f"two walks, to {walk} and to {to}: a message holds one", where))
        return found

    def _line_slips(self, reply) -> list[Problem]:
        """A line addressed to no real listener."""
        world, whom = self.rnd.world, "it is not clear whom you are speaking to"
        found = []
        for line in reply.lines:
            names = [n for n in (line.to if isinstance(line.to, list) else [line.to]) if n]
            if is_everyone(line.to):
                continue
            if world.player_id in names:
                found.append(Problem("lines: 'to' must not include the player herself", whom))
            elif any(world.handle_type(n) != HandleType.CHARACTER for n in names):
                found.append(Problem(f"lines: 'to' {line.to!r} must be character ids or \"{EVERYONE}\"", whom))
        return found

    def _statement_problems(self, reply, audiences_named: bool) -> list[Problem]:
        """Facts and audiences the words do not bear out."""
        telling = "it is not clear what you mean to tell them"
        found = []
        listed = [f.id for f in reply.facts] + [f.id for line in reply.lines for f in line.facts]
        unknown = [f for f in listed if f not in self.held]
        if unknown:
            found.append(Problem(f"facts {unknown} are not in FACTS YOU HOLD or ACCUSATIONS", telling))
        for line in reply.lines:
            unsaid = [f.id for f in line.facts if not says_it(self.rnd.world, f)]
            if unsaid:
                found.append(Problem(f"line {line.words!r}: the quote for {unsaid} does not say what that fact says; "
                                     "list a fact only when the line states it", telling))
            problem = basis_problem(self.rnd, line) if audiences_named else None
            if problem:
                found.append(Problem(f"line {line.words!r}: {problem}", "it is not clear whom you are speaking to"))
        return found


def check_interpreter(rnd: Round) -> ReadingCheck:
    return ReadingCheck(rnd)
