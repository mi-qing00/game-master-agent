"""The narrator: the round as the player perceived it, told in order, with every line word for word (D25, D44).

    her view of the chronicle (this round, in order)
        -> RoundPassage: one beat per event; a line she hears or a gesture she sees becomes a slot {L1}, {L2}...
        -> narrator model: prose around the slots, each slot once, in order (the check sends anything else back)
        -> the engine fills each slot with the line as spoken, gesture beside it

So the narrator chains the round into one story, but never retells a line (it only sees where the line goes)
and never decides an outcome: refused deeds reach it marked refused, and a rule's visible outcome (the flinch
from silver) reaches it as an event like any other. If the model fails, the engine tells the beats itself.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

from gm.engine.models.world import ChronicleEvent, SocialWorld
from gm.engine.prompts.views import people
from gm.engine.rules.chronicle import NARRATOR_VIEW, ChronicleView, render
from gm.engine.rules.grid import area_of
from gm.engine.rules.round import Round
from gm.engine.rules.speech import WITHHELD
from gm.engine.rules.witness import Sense
from gm.frontends.cli.screens import layout

NARRATOR_VERSION = "narrator-9.2"
SLOT = re.compile(r"\{L(\d+)\}")
QUIET = "The fire crackles. Nobody moves."


def narrator_system(world: SocialWorld) -> str:
    lore = "\n".join(f"- {line}" for line in world.lore)
    return f"""You narrate a text game for the player, in second person, as she experiences it.
World: {world.title}.
{lore}

Each message gives what the player typed, then EVENTS: everything she perceived this round, in the order it
happened. A spoken line is given with a slot such as {{L2}}: wherever you put the slot, the game prints that
line word for word with the speaker's gesture beside it. Every other event says whose it is: "you did" and
"you tried" are her own deeds (the record names her, {world.characters[world.player_id].name}, but she is
"you"); "happened" and "refused" are what she saw others do or try.

Write one passage that tells the round in order:
1. Put every slot in the passage exactly once, in the order given, each on a line of its own. Around them,
   write what happens: who moves, what changes, what she sees, the mood. A sentence or two between lines is
   plenty; a round with little in it is a short passage.
2. A line speaks for itself: do not quote, repeat or sum up its words. You may show how someone takes it
   ("Her eyes narrow.").
3. An event marked refused or "you tried" did not happen. Tell it as an attempt that fails, or leave it out;
   never as done.
4. Tell what the events give and nothing more: no new people, items, wounds or happenings, and no hidden truth
   (who the werewolf is, or anything she did not perceive). What someone claims in a line is only a claim.
   Each person is where the SCENE puts them ("where", "room"); someone in another room is not in sight.
5. Dice rolls and system notices are not part of the story.
6. If PLAYER INTENT is a question for the game master, answer it plainly from the SCENE, then tell the round.
Reply with the passage only."""


@dataclass
class Beat:
    """One perceived event; `slot` is set when the game prints it as a line."""

    event: ChronicleEvent
    sense: Sense
    slot: int | None = None
    line: tuple[str, str] | None = None


class RoundPassage:
    """The round as `viewer` perceived it, in order: the narrator's input, its check, and the rendering."""

    def __init__(self, rnd: Round, viewer: str) -> None:
        self.rnd, self.viewer = rnd, viewer
        self.beats: list[Beat] = []
        for event, sense in ChronicleView(viewer, NARRATOR_VIEW).events(rnd):
            beat = Beat(event, sense)
            index = event.data.get("line")
            if event.kind == "said" and sense == "full" and isinstance(index, int) and index < len(rnd.lines):
                printed = dialogue_lines(rnd, [rnd.lines[index]], viewer)
                if printed:
                    beat.slot, beat.line = len([b for b in self.beats if b.slot]) + 1, printed[0]
            self.beats.append(beat)

    @property
    def slots(self) -> list[int]:
        return [b.slot for b in self.beats if b.slot]

    def events(self) -> list[dict[str, Any]]:
        """The beats as the narrator is given them. A line shows its words (so the prose can react to it) but
        never its gesture (D34): that is printed beside the line, so the narrator cannot retell it."""
        out: list[dict[str, Any]] = []
        for b in self.beats:
            e = b.event
            if b.slot:
                to = "everyone" if e.data.get("everyone") else [
                    "you" if t == self.viewer else self.rnd.name(t) for t in e.data.get("to", [])]
                speaker = "you" if e.actor == self.viewer else self.rnd.name(e.actor)
                volume = e.data.get("volume")
                out.append({"slot": f"{{L{b.slot}}}", "speaker": speaker, "to": to,
                            **({"volume": volume} if volume and volume != "talk" else {}),
                            "words": e.data.get("words") or "(a gesture, no words)"})
            elif e.kind == "refused":
                out.append({"you tried" if e.actor == self.viewer else "refused": render(e, b.sense)})
            elif e.kind != "said" or b.sense == "partial":
                # D49: her own deeds are marked as hers; given only as "Red Riding Hood climbs...", the narrator
                # twice told her as someone beside "you" (sample run, rounds 6 and 8).
                out.append({"you did" if e.actor == self.viewer else "happened": render(e, b.sense)})
        return out

    def check(self, text: str) -> str | None:
        """Every slot exactly once, in order, and no slot that does not exist."""
        found = [int(n) for n in SLOT.findall(text)]
        if found == self.slots:
            return None
        missing = [f"{{L{n}}}" for n in self.slots if n not in found]
        unknown = [f"{{L{n}}}" for n in dict.fromkeys(found) if n not in self.slots]
        twice = [f"{{L{n}}}" for n in dict.fromkeys(found) if found.count(n) > 1]
        parts = ([f"missing {missing}"] if missing else []) + ([f"not in EVENTS {unknown}"] if unknown else []) + (
            [f"used more than once {twice}"] if twice else [])
        return ("put each slot exactly once, in the order given: " + "; ".join(parts or ["the order is wrong"])
                + f". The slots, in order: {[f'{{L{n}}}' for n in self.slots]}")

    def engine_text(self) -> str:
        """The round told by the engine, for when the narrator fails: each event's own words, slots in place."""
        parts = [f"{{L{b.slot}}}" if b.slot else render(b.event, b.sense) for b in self.beats
                 if b.slot or b.event.kind != "said" or b.sense == "partial"]
        return "\n".join(parts) or QUIET

    def render(self, text: str) -> list[tuple[str, Any]]:
        """The passage as printable parts in order: ("prose", text) and ("line", (who, what))."""
        lines = {b.slot: b.line for b in self.beats if b.slot}
        parts: list[tuple[str, Any]] = []
        position = 0
        for match in SLOT.finditer(text):
            _prose(parts, text[position:match.start()])
            line = lines.get(int(match.group(1)))
            if line:
                parts.append(("line", line))
            position = match.end()
        _prose(parts, text[position:])
        return parts


def _prose(parts: list[tuple[str, Any]], text: str) -> None:
    text = " ".join(text.split())
    if text:
        parts.append(("prose", text))


def as_text(parts: list[tuple[str, Any]]) -> str:
    """Printable parts as one plain text (logs, transcripts, evals)."""
    return "\n".join(value if kind == "prose" else f"{value[0]} {value[1]}" for kind, value in parts)


def narrator_user(rnd: Round, player_input: str, intent: str | None, passage: RoundPassage,
                  ends: bool = False) -> str:
    """The narrator's input for one round. When the round ends the night, it says only that (D52): the ending's
    own text is shown on its screen right after, and it may hold a hidden truth the passage must not tell."""
    world, state = rnd.world, rnd.state
    player = world.player_id
    clock = world.clock[rnd.number - 1] if 0 < rnd.number <= len(world.clock) else ""
    scene = {"room": area_of(world, state, player), "people": people(rnd, player),
             "fixtures": {f: world.fixtures[f].description for f in world.fixtures
                          if area_of(world, state, f) == area_of(world, state, player)},
             "layout": layout(world, state, player)}
    return "\n\n".join([
        f"PLAYER TYPED: {player_input}",
        *([f"PLAYER INTENT: {intent}"] if intent else []),
        "EVENTS (in order): " + (json.dumps(passage.events()) if passage.beats else "(nothing happened)"),
        "SCENE: " + json.dumps(scene),
        f"MOON: {clock}",
        *(["THE NIGHT ENDS with these events. What comes after is told apart, so the passage can stop at the "
           "last moment the events give."] if ends else []),
    ])


def dialogue_lines(rnd: Round, lines: list[dict[str, Any]], viewer: str) -> list[tuple[str, str]]:
    """The round's spoken lines as (who, what) pairs, word for word, as the viewer heard them (D25). The viewer's
    own lines are included, as "You" (design review 7B), so the player sees what the game understood she said."""
    out = []
    for line in lines:
        own = line["speaker"] == viewer
        name = "You" if own else rnd.name(line["speaker"])
        name = name[0].upper() + name[1:]
        gesture = _gesture(line.get("gesture"))
        if not line["words"]:
            if gesture and not own:
                out.append((name, gesture + "."))  # D34: a gesture alone is its own line
            continue
        if line["words"] == WITHHELD:
            out.append((name, "starts to say something, then thinks better of it."))
            continue
        if line["everyone"]:
            to = " (to everyone)"
        elif line["to"]:
            to = " (to " + ", ".join("you" if t == viewer else rnd.name(t) for t in line["to"]) + ")"
        else:
            to = ""
        said = f'"{line["words"]}"'
        out.append((f"{name}{to}:", f"{said} [{gesture}]" if gesture and not own else said))
    return out


def _gesture(text: str | None) -> str:
    """A gesture as printed beside a line: trimmed, no closing stop, lower-case first letter ("wipes the mug")."""
    text = (text or "").strip().rstrip(".")
    return text[:1].lower() + text[1:] if text else ""


def dialogue(rnd: Round, lines: list[dict[str, Any]], viewer: str) -> str:
    """The spoken lines as text, printed after the narration so no model can summarise or reword them."""
    return "\n".join(f"{who} {what}" for who, what in dialogue_lines(rnd, lines, viewer))
