"""What every model client offers: one call in, one timed ModelReply out. Prompts live with the engine."""

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ModelReply:
    text: str
    reasoning: str | None = None
    latency_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    model: str | None = None  # the model that answered; None when no real model did (scripts, replays)
    extra: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    """Anything with this method can drive the agents: a provider in play, a script in tests, a record in replay.
    A client may also offer reply_for(key, messages, role), which the harness prefers (scripts and replays)."""

    model: str

    def reply(self, messages: list[dict[str, str]], role: str) -> ModelReply: ...
