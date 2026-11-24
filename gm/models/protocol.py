"""Shapes exchanged between the model, the engine and the event log."""

from typing import Any

from pydantic import Field, model_validator

from gm.models.base import StrictModel
from gm.models.enums import DeclineReason, Direction, ReasonCode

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
    to: str | None = Field(default=None, description="An entity, zone name, or 'player'.")
    direction: Direction | None = None
    steps: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _one_form(self) -> "MoveArgs":
        if (self.to is None) == (self.direction is None):
            raise ValueError("give exactly one of 'to' or 'direction'")
        if self.steps is not None and self.direction is None:
            raise ValueError("'steps' only goes with 'direction'")
        return self


class AttackArgs(StrictModel):
    target: str


class UseItemArgs(StrictModel):
    item: str
    target: str | None = None


class InteractArgs(StrictModel):
    target: str
    say: str | None = Field(default=None, max_length=300, description="What the player says, if talking.")


class DeclineArgs(StrictModel):
    reason: DeclineReason
    request: str = Field(max_length=200, description="The part of the player's request that cannot happen.")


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
