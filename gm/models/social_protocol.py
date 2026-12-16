"""Typed replies the models return in a social world. Validated before the engine sees them (C7).

Every name in a reply must come from the closed lists in that model's briefing; the loop checks
that and sends one retry with the problem, then falls back to the role's safe default.
"""

from typing import Any, Literal

from pydantic import Field

from gm.models.base import StrictModel
from gm.models.social import Manner


class InterpreterReply(StrictModel):
    """The player's message, read as at most one move plus one command (D8)."""

    kind: Literal["act", "question", "clarify", "decline"] = Field(
        description="act: the character does something. question: asks the game master. clarify: unclear, ask "
        "back. decline: nothing in the game can do it (attacks too: Red Riding Hood is unarmed).")
    intent: str = Field(default="", max_length=120)
    move: str | None = Field(default=None, description="Where to walk first: a person, fixture, room or home.")
    command: str | None = Field(default=None, description="A command from the menu, or null.")
    params: dict[str, Any] = Field(default_factory=dict)
    facts: list[str] = Field(default_factory=list, description="Fact ids the words convey, from FACTS YOU HOLD.")
    persuade: bool = False
    manner: Manner = Manner.CALM
    question: str | None = Field(default=None, max_length=200, description="For clarify: one short question.")
    reason: str | None = Field(default=None, max_length=160, description="For decline: what cannot happen.")


class Judgment(StrictModel):
    category: str
    toward: str


class NpcReply(StrictModel):
    """One NPC's turn: an optional move, at most one command, its line, and its verdicts (D6, D9)."""

    move: str | None = None
    command: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    words: str | None = Field(default=None, max_length=400)
    gesture: str | None = Field(default=None, max_length=120)
    facts: list[str] = Field(default_factory=list)
    persuade: bool = False
    manner: Manner = Manner.CALM
    beliefs: dict[str, Literal["believe", "doubt"]] = Field(default_factory=dict)
    judgments: list[Judgment] = Field(default_factory=list)


class WitnessReply(StrictModel):
    """Batched judgments for witnesses who do not take a turn this round."""

    judgments: dict[str, list[Judgment]] = Field(default_factory=dict)
    beliefs: dict[str, dict[str, Literal["believe", "doubt"]]] = Field(default_factory=dict)


class ChoiceReply(StrictModel):
    """The one-werewolf choice: which accusation the NPC believes."""

    believe: str
