"""Words and gestures that hand an item over (D46, D43.8, D53).

Only a command moves an item. A gesture that "slides the bowl of stew across the counter" moves nothing, so
the record and the story part ways: the girl is told she has a bowl the engine never gave her. This module
finds such hand-overs, by world data alone (`rules.handover`), so a reply check can send the reply back once.

A hand-over is a hand-over word used as a verb on an item (D53): the word does not follow a possessive or an
article ("eyes on his hands" is a noun), and a word naming the item comes within `window` words after it, in
the same sentence. Every problem quotes the words that matched, so the agent knows what to rewrite.

    gesture / words ──▶ handovers(world, text, speech) ──▶ [(item, "hands her the rope")]
                                                            └─▶ handover_problem(rnd, npc, ...)
                                                                 ├─ not held: "you do not hold it" + what would work
                                                                 └─ held, no command moving it (gestures only)
"""

import re

from gm.engine.models.world import HandleType, SocialWorld
from gm.engine.rules.primitives import holding_remedy
from gm.engine.rules.round import Round

SENTENCE = re.compile(r"(?<=[.!?;])\s+")
WORD = re.compile(r"\w[\w']*")


def item_words(world: SocialWorld, item: str) -> list[str]:
    """The words that name an item: its `called` list and the last word of its id."""
    return [*world.items[item].called, item.split("_")[-1]]


def _at(tokens: list[str], start: int, phrase: list[str]) -> bool:
    return tokens[start:start + len(phrase)] == phrase


def handovers(world: SocialWorld, text: str, speech: bool) -> list[tuple[str, str]]:
    """(item, the matched words) for each item the text hands over, in order, each item once."""
    rules = world.rules.handover
    verbs = [WORD.findall(w.lower()) for w in (rules.speech if speech else rules.gesture)]
    names = {item: [WORD.findall(w.lower()) for w in item_words(world, item)] for item in world.items}
    found: list[tuple[str, str]] = []
    for sentence in SENTENCE.split(text or ""):
        tokens = WORD.findall(sentence.lower())
        for i in range(len(tokens)):
            verb = next((v for v in verbs if v and _at(tokens, i, v)), None)
            if verb is None or (i > 0 and tokens[i - 1] in rules.not_after):
                continue
            after = i + len(verb)
            for j in range(after, min(len(tokens), after + rules.window)):
                hit = next(((item, n) for item, ns in names.items() for n in ns if n and _at(tokens, j, n)), None)
                if hit:
                    item, name = hit
                    if item not in [f for f, _ in found]:
                        found.append((item, " ".join(tokens[i:j + len(name)])))
                    break
    return found


def handed(world: SocialWorld, text: str, speech: bool) -> list[str]:
    """Items the text hands over."""
    return [item for item, _ in handovers(world, text, speech)]


def moved_by(world: SocialWorld, params: dict) -> set[str]:
    """The items a command's params name: the ones the command could move."""
    return {v for k, v in params.items() if isinstance(v, str) and world.handle_type(v) is HandleType.ITEM}


def handover_problem(rnd: Round, npc: str, gesture: str | None, words: str | None,
                     command_params: dict | None) -> str | None:
    """Why a reply's gesture or words hand over an item the engine will not move, or None."""
    world, state = rnd.world, rnd.state
    moved = moved_by(world, command_params or {})
    given = [(i, "gesture", "hands", said) for i, said in handovers(world, gesture or "", speech=False)]
    given += [(i, "words", "hand", said) for i, said in handovers(world, words or "", speech=True)
              if i not in [g[0] for g in given]]
    for item, where, verb, said in given:
        name = rnd.name(item)
        if state.holders.get(item) != npc:
            return (f'your {where} ("{said}") {verb} over the {name}, but you do not hold it. '
                    f"{holding_remedy(rnd, npc, item)} Rewrite them so they do not give what you do not have")
        if where == "gesture" and item not in moved:
            return (f'your gesture ("{said}") hands over the {name}, but nothing in your reply does it: if you '
                    "mean to, do it with a command that names the item; if not, rewrite the gesture")
    return None


__all__ = ["handed", "handover_problem", "handovers", "item_words", "moved_by"]
