"""Schema for one line of events.jsonl.

One event = one player input. Because the agent may call up to three tools
for one input, an event holds a list of steps. Each step is one legal-or-not
player tool call, followed by the monsters' replies if it was legal.
"""

from typing import Any

from pydantic import Field

from gm.models.base import StrictModel
from gm.models.protocol import Result
from gm.models.state import GameState


class ToolCall(StrictModel):
    actor: str
    proposal: dict[str, Any] = Field(description="Raw proposal, kept even when malformed.")
    result: Result
    rolls: list[int] = Field(default_factory=list, description="Every die value used, in order.")


class Step(StrictModel):
    player: ToolCall
    monsters: list[ToolCall] = Field(default_factory=list)
    state_before: GameState
    state_after: GameState


class Event(StrictModel):
    schema_version: int
    session_id: str
    index: int = Field(ge=0, description="Position of this event in the log.")
    timestamp: str
    player_input: str
    observation: dict[str, Any] = Field(default_factory=dict)
    steps: list[Step] = Field(default_factory=list)
    narration: str | None = None
    trace: dict[str, Any] = Field(default_factory=dict, description="Model calls: latency, tokens, raw replies.")
