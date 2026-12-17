"""The narrator, and the dialogue printed word for word after its text (D25)."""

import json
from typing import Any

from gm.models.social import SocialWorld
from gm.social.conversations import WITHHELD
from gm.social.grid import area_of
from gm.social.prompts.views import (
    people,
)
from gm.social.round import Round
from gm.social.screens import layout_text

NARRATOR_VERSION = "narrator-8.0"


def narrator_system(world: SocialWorld) -> str:
    lore = "\n".join(f"- {line}" for line in world.lore)
    return f"""You narrate a text game for the player, in second person, as she experiences it.
World: {world.title}.
{lore}

Each message gives WHAT THE PLAYER DID, WHAT SHE PERCEIVED this round (engine facts), the LINES spoken
(who said them and to whom), the SCENE around her, and the moon's progress.

The game prints every LINE word for word right after your text, with the speaker's gesture beside it. Your
part is everything else.

Rules:
1. One to three sentences: who moves where, what changes in the room, the mood. Keep the menace and the
   warmth. Leave the speakers' gestures and glances to the printed lines; do not add your own.
2. Never quote, repeat, paraphrase or summarise what anyone said, the player included. You may show who
   turns to whom or how someone reacts ("Her eyes narrow."), never the content of their words.
3. Never invent people, items, wounds or events. Never state a hidden truth: who the werewolf is, or anything
   not in what she perceived. Describe what people do, not what they secretly are.
4. What someone claims in a LINE is only a claim. Never make it real in your text: if someone says they
   heard a noise, you do not describe the noise.
5. Do not restate dice rolls or system notices; show their outcome.
6. If PLAYER INTENT is a question for the game master, answer it plainly from the SCENE.
Reply with the narration only."""


def narrator_user(rnd: Round, player_input: str, intent: str | None, lines: list[dict[str, Any]],
                  ending_text: str | None) -> str:
    world, state = rnd.world, rnd.state
    player = world.player_id
    clock = world.clock[rnd.number - 1] if 0 < rnd.number <= len(world.clock) else ""
    # D34: gestures are printed with their lines, so the narrator never sees them and cannot retell or enlarge
    # one (the innkeeper's glance became "his gaze flicks to the woodcutter's corner").
    heard = [{"speaker": rnd.name(line["speaker"]), "words": line["words"],
              "to": "everyone" if line["shout"] else [rnd.name(t) for t in line["to"]]}
             for line in lines if line["words"]]
    scene = {"room": area_of(world, state, player), "people": people(rnd, player),
             "fixtures": {f: world.fixtures[f].description for f in world.fixtures
                          if area_of(world, state, f) == area_of(world, state, player)},
             "layout": layout_text(world, state, player)}
    return "\n\n".join([
        f"PLAYER SAID: {player_input}",
        *([f"PLAYER INTENT: {intent}"] if intent else []),
        "WHAT SHE PERCEIVED: " + json.dumps(rnd.perceived.get(player, []) + [n["text"] for n in rnd.notices]),
        "LINES: " + (json.dumps(heard) if heard else "(nobody spoke)"),
        "SCENE: " + json.dumps(scene),
        f"MOON: {clock}",
        *([f"THE NIGHT ENDS: {ending_text}"] if ending_text else []),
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
        if line["shout"]:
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
