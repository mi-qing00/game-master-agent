"""GLM through Zhipu's OpenAI-compatible API, served per role from its AgentProfile."""

import time
from typing import Any

from gm.agents.client import ModelReply
from gm.agents.profiles import AgentSettings


class ZhipuClient:
    """If the API rejects a role's reasoning setting, the call is retried without it and that role stops sending
    it, so a wrong guess costs one request, not the game."""

    def __init__(self, settings: AgentSettings) -> None:
        self.settings = settings
        self.model = ", ".join(settings.models)
        self._rejected: set[str] = set()  # roles whose reasoning setting the API refused
        self._client: Any = None

    def _api(self) -> Any:
        if self._client is None:
            from openai import OpenAI  # imported on first call, so the engine and tests never need it

            self._client = OpenAI(api_key=self.settings.api_key, base_url=self.settings.base_url,
                                  timeout=self.settings.timeout_s, max_retries=2)
        return self._client

    def _reasoning(self, role: str) -> str:
        return "default" if role in self._rejected else self.settings.profile(role).reasoning

    def _extra(self, role: str) -> dict[str, Any]:
        setting = self._reasoning(role)
        if setting in ("low", "high", "max"):
            return {"reasoning_effort": setting}
        if setting == "off":
            return {"thinking": {"type": "disabled"}}
        return {}

    def request(self, messages: list[dict[str, str]], role: str) -> dict[str, Any]:
        """The request for one call, from the role's profile (without the reasoning setting)."""
        profile = self.settings.profile(role)
        kwargs: dict[str, Any] = {"model": profile.model, "messages": messages, "temperature": profile.temperature}
        if profile.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        return kwargs

    def reply(self, messages: list[dict[str, str]], role: str) -> ModelReply:
        from openai import BadRequestError

        profile = self.settings.profile(role)
        kwargs = self.request(messages, role)
        extra = self._extra(role)
        note: dict[str, Any] = {"reasoning_setting": self._reasoning(role)}
        started = time.perf_counter()
        try:
            response = self._api().chat.completions.create(**kwargs, extra_body=extra or None)
        except BadRequestError as exc:
            if not extra:
                raise
            note["reasoning_setting_rejected"] = str(exc)[:200]
            self._rejected.add(role)
            response = self._api().chat.completions.create(**kwargs)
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
            model=getattr(response, "model", None) or profile.model,
            extra=note,
        )
