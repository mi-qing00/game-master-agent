"""The language-model client both engines share: one call in, one ModelReply out, timed. Prompts live
with the engine that uses them (tool_engine/prompts.py, social/prompts/)."""

import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from gm.core.config import Settings


@dataclass
class ModelReply:
    text: str
    reasoning: str | None = None
    latency_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    """Anything with this method can drive the agent: Zhipu in play, a script in tests."""

    model: str

    def reply(self, messages: list[dict[str, str]], role: str) -> ModelReply: ...


class ZhipuClient:
    """GLM through Zhipu's OpenAI-compatible API, with a reasoning setting per role.

    Reasoning settings: "default" (send nothing), "low" / "high" / "max" (reasoning_effort),
    "off" (thinking disabled). If the API rejects a setting, the call is retried without it
    and that role stops sending it, so a wrong guess costs one request, not the game.
    """

    def __init__(self, settings: Settings) -> None:
        from openai import OpenAI  # imported here so the engine and tests never need it

        self.model = settings.model
        self.temperature = settings.temperature
        self.reasoning = dict(settings.reasoning)
        self._client = OpenAI(api_key=settings.api_key, base_url=settings.base_url,
                              timeout=settings.timeout_s, max_retries=2)

    def _extra(self, role: str) -> dict[str, Any]:
        setting = self.reasoning.get(role, "default")
        if setting in ("low", "high", "max"):
            return {"reasoning_effort": setting}
        if setting == "off":
            return {"thinking": {"type": "disabled"}}
        return {}

    def reply(self, messages: list[dict[str, str]], role: str) -> ModelReply:
        from openai import BadRequestError

        kwargs: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": self.temperature}
        if role == "planner":
            kwargs["response_format"] = {"type": "json_object"}
        extra = self._extra(role)
        note: dict[str, Any] = {"reasoning_setting": self.reasoning.get(role, "default")}
        started = time.perf_counter()
        try:
            response = self._client.chat.completions.create(**kwargs, extra_body=extra or None)
        except BadRequestError as exc:
            if not extra:
                raise
            note["reasoning_setting_rejected"] = str(exc)[:200]
            self.reasoning[role] = "default"
            response = self._client.chat.completions.create(**kwargs)
        latency_ms = int((time.perf_counter() - started) * 1000)
        message = response.choices[0].message
        extras = message.model_extra or {}
        usage = response.usage
        return ModelReply(
            text=message.content or "",
            reasoning=extras.get("reasoning_content"),
            latency_ms=latency_ms,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            extra=note,
        )


# ====================================================================== planner


QUOTED = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')


def split_quotes(text: str) -> tuple[list[str], str]:
    """'show him the gold. "is this enough"' -> (["is this enough"], "show him the gold."). Done in code so
    the planner never has to decide whether words in quotes were spoken: they always were."""
    spoken = [(a or b).strip() for a, b in QUOTED.findall(text) if (a or b).strip()]
    rest = " ".join(QUOTED.sub(" ", text).split())
    return spoken, rest
