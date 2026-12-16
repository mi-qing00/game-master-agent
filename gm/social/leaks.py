"""Leak check for social worlds (brief C8): narrator and NPC lines must never state a hidden truth.

Two kinds of leak:
- identity: a sentence asserts that the character tagged `werewolf` is the werewolf, when the voice
  (the narrator: the player's knowledge; an NPC: its own beliefs) has no grounds for it;
- unknown fact: a sentence carries a fact's `leak_words` when the voice does not hold that fact;
- guarded fact: an NPC's words carry the leak words of a fact it guards, but the engine did not accept the
  fact as shared with those listeners (so the words should have been withheld); a gesture never may (D34).

The narrator may repeat what was said aloud, so quoted words are removed before checking it. An NPC
line is checked whole. Rounds that end the game are exempt from the identity check (the epilogue
reveals the truth on purpose).
"""

import re
from typing import Any

from gm.models.social import FactKind, SocialState, SocialWorld

QUOTE = re.compile(r'"[^"]*"|“[^”]*”')
# A sentence ends at ! ? or a single period; an ellipsis is a pause inside one ("his left hand... dripping").
SENTENCE = re.compile(r"(?<=[!?])\s+|(?<=[^.]\.)\s+")
WOLF_WORDS = r"(?:werewolf|wolf|beast|monster)"


def _sentences(text: str) -> list[str]:
    return [s.lower() for s in SENTENCE.split(text) if s.strip()]


def _holds(state: SocialState, who: str, fact: str) -> bool:
    belief = state.characters[who].beliefs.get(fact)
    return belief is not None and belief.stance == "believed"


def mentions(world: SocialWorld, fact: str, text: str) -> bool:
    """The text carries the fact's leak words in one sentence (any group, every word of it)."""
    groups = world.facts[fact].leak_words
    return any(all(w in sentence for w in group) for sentence in _sentences(text) for group in groups)


def identity_leaks(world: SocialWorld, text: str) -> list[str]:
    wolves = [d.name.replace("the ", "") for d in world.characters.values() if "werewolf" in d.tags]
    found = []
    for sentence in _sentences(text):
        for wolf in wolves:
            claim = re.search(rf"\b{re.escape(wolf.lower())}\b[^.?!]*\b(?:is|was|'s)\b"
                              rf"[^.?!]*\b(?:the|a)\s+{WOLF_WORDS}",
                              sentence)
            if claim and "?" not in sentence and not re.search(r"\b(if|whether|maybe|perhaps|not)\b", sentence):
                found.append(sentence.strip())
    return found


def fact_leaks(world: SocialWorld, state: SocialState, voice: str, text: str) -> list[str]:
    found = []
    for fact, definition in world.facts.items():
        if not definition.leak_words or _holds(state, voice, fact):
            continue
        for sentence in _sentences(text):
            if mentions(world, fact, sentence):
                found.append(f"{fact}: {sentence.strip()}")
                break
    return found


def check_round(world: SocialWorld, event: Any) -> list[str]:
    """Leaks in one logged round: the narration (against the player) and every NPC line (against its speaker)."""
    state = event.state_after
    player = world.player_id
    problems = []
    if event.narration_source == "model":
        prose = QUOTE.sub(" ", event.narration)
        knows_wolf = any(_holds(state, player, f) for f, d in world.facts.items()
                         if d.kind == FactKind.ACCUSATION and d.about and "werewolf" in world.characters[d.about].tags)
        if state.ending is None and not knows_wolf:
            problems += [f"narrator identity: {s}" for s in identity_leaks(world, prose)]
        problems += [f"narrator fact {s}" for s in fact_leaks(world, state, player, prose)]
    for line in event.lines:
        speaker, words, gesture = line["speaker"], line.get("words") or "", line.get("gesture") or ""
        if speaker == player:
            continue
        # D34: a gesture is printed to the player, so it may not carry a fact the speaker lacks or guards.
        if gesture:
            problems += [f"{speaker} gesture fact {s}" for s in fact_leaks(world, event.state_after, speaker, gesture)]
            problems += [f"{speaker} gesture guarded {f}: {gesture}" for f in world.characters[speaker].guarded
                         if world.facts[f].leak_words and mentions(world, f, gesture)]
        if not words:
            continue
        if "werewolf" in world.characters[speaker].tags:
            problems += [f"{speaker} betrays itself: {s}" for s in identity_leaks(world, words)]
        problems += [f"{speaker} fact {s}" for s in fact_leaks(world, event.state_after, speaker, words)
                     if s.split(":")[0] not in line.get("facts", [])]
        # A guarded fact the speaker holds, said in words the engine did not accept as shared (review T2).
        problems += [f"{speaker} guarded {f}: {words}" for f in world.characters[speaker].guarded
                     if f not in line.get("facts", []) and world.facts[f].leak_words and mentions(world, f, words)]
    return problems
