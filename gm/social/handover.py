"""Words and gestures that hand an item over (D46, D43.8).

Only a command moves an item. A gesture that "slides the bowl of stew across the counter" moves nothing, so
the record and the story part ways: the girl is told she has a bowl the engine never gave her. This module
finds such hand-overs, by world data alone (`rules.handover` words in one sentence with a word naming an
item), so a reply check can send the reply back once.

    gesture / words ──▶ handed(world, text, speech) ──▶ [item ids] ──▶ handover_problem(rnd, npc, reply)
                                                                         ├─ not held: "you do not hold it"
                                                                         └─ held, no command moving it
                                                                            (gestures only): "do it, or reword"
"""

import re

from gm.models.social import HandleType, SocialWorld
from gm.social.round import Round

SENTENCE = re.compile(r"(?<=[.!?;])\s+")


def item_words(world: SocialWorld, item: str) -> list[str]:
    """The words that name an item: its `called` list and the last word of its id."""
    return [*world.items[item].called, item.split("_")[-1]]


def _has(sentence: str, word: str) -> bool:
    return re.search(rf"(?<![\w']){re.escape(word.lower())}(?![\w'])", sentence) is not None


def handed(world: SocialWorld, text: str, speech: bool) -> list[str]:
    """Items the text hands over: a hand-over word and a word naming the item in the same sentence."""
    words = world.rules.handover.speech if speech else world.rules.handover.gesture
    found: list[str] = []
    for sentence in (s.lower() for s in SENTENCE.split(text or "") if s.strip()):
        if not any(_has(sentence, w) for w in words):
            continue
        found += [item for item in world.items
                  if item not in found and any(_has(sentence, w) for w in item_words(world, item))]
    return found


def moved_by(world: SocialWorld, params: dict) -> set[str]:
    """The items a command's params name: the ones the command could move."""
    return {v for k, v in params.items() if isinstance(v, str) and world.handle_type(v) is HandleType.ITEM}


def handover_problem(rnd: Round, npc: str, gesture: str | None, words: str | None,
                     command_params: dict | None) -> str | None:
    """Why a reply's gesture or words hand over an item the engine will not move, or None."""
    world, state = rnd.world, rnd.state
    moved = moved_by(world, command_params or {})
    given = [(i, "gesture") for i in handed(world, gesture or "", speech=False)]
    given += [(i, "words") for i in handed(world, words or "", speech=True) if (i, "gesture") not in given]
    for item, where in given:
        name = item.replace("_", " ")
        if state.holders.get(item) != npc:
            return (f"your {where} hand over the {name}, but you do not hold it: rewrite them so they do not give "
                    "what you do not have")
        if where == "gesture" and item not in moved:
            return (f"your gesture hands over the {name}, but nothing in your reply does it: if you mean to, "
                    "do it with a command that names the item; if not, rewrite the gesture")
    return None


__all__ = ["handed", "handover_problem", "item_words", "moved_by"]
