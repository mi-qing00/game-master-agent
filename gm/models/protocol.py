"""Shapes exchanged between the model, the engine and the event log."""

from typing import Any

from pydantic import Field, model_validator

from gm.models.base import StrictModel
from gm.models.enums import DeclineReason, DialogueAct, Direction, ReasonCode

# ---------------------------------------------------------------- the model's reply


class Proposal(StrictModel):
    """What an actor (the model for the player, a behavior for a monster) asks for.

    `action` is a plain string on purpose: an action outside the registry is a
    well-formed proposal that the engine rejects with `unknown_action`, so the
    log records exactly what the model asked for.
    """

    action: str
    argument: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------- tool arguments


class MoveArgs(StrictModel):
    to: str | None = Field(default=None, description="Name of a known entity or a zone. The engine finds the path.")
    direction: Direction | None = Field(default=None, description="Walk this way instead of towards a target.")
    steps: int | None = Field(default=None, ge=1, description="Only with direction. Capped by the player's speed.")

    @model_validator(mode="after")
    def _one_form(self) -> "MoveArgs":
        if (self.to is None) == (self.direction is None):
            raise ValueError("give exactly one of 'to' or 'direction'")
        if self.steps is not None and self.direction is None:
            raise ValueError("'steps' only goes with 'direction'")
        return self


class AttackArgs(StrictModel):
    target: str = Field(description="Name of a known creature on a neighbouring tile.")


class UseItemArgs(StrictModel):
    item: str = Field(description="An item the player carries.")
    target: str | None = Field(
        default=None, description="Who to use it on (for example the merchant). Omit for yourself."
    )


class InteractArgs(StrictModel):
    target: str = Field(description="A gate to open, or a person to talk to, on a neighbouring tile.")
    say: str | None = Field(
        default=None,
        max_length=300,
        description="The player's spoken words, copied exactly (their earlier words if they ask to repeat them). "
        "Omit if they gave no words: never write words for them.",
    )
    dialogue: DialogueAct | None = Field(
        default=None,
        description="When talking: what the player is doing in the conversation (greet, chat, ask_about, "
        "ask_for_help, ask_for, bargain, threaten, farewell). Omit for a gate.",
    )
    about: str | None = Field(
        default=None,
        max_length=40,
        description="For ask_about and ask_for: the thing, in one or two words from the player or STATE.",
    )


class DeclineArgs(StrictModel):
    reason: DeclineReason
    request: str | None = Field(
        default=None, max_length=200,
        description="The part of the player's request that cannot happen. If omitted, the agent fills it in.")


# ---------------------------------------------------------------- results


class Result(StrictModel):
    """The envelope every tool returns, legal or not."""

    ok: bool
    reason: ReasonCode | None = None
    message: str
    data: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def fail(cls, reason: ReasonCode, message: str, **data: Any) -> "Result":
        return cls(ok=False, reason=reason, message=message, data=data)

    @classmethod
    def success(cls, message: str, **data: Any) -> "Result":
        return cls(ok=True, message=message, data=data)
