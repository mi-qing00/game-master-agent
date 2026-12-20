"""Which model plays each agent role, and how: one profile per role, read from the environment.

A role is what the engine asks for ("planner" is the interpreter, "npc", "narrator", "judge"); the profile is
how the model gateway serves it. Changing a role's model or reasoning is one setting, never a code change (F11).
"""

import os
from dataclasses import dataclass

from gm.core.config import load_dotenv

ENDPOINTS = {
    "international": "https://api.z.ai/api/paas/v4",
    "mainland": "https://open.bigmodel.cn/api/paas/v4",
}
DEFAULT_MODEL = "glm-5.3-flash"
DEFAULT_TEMPERATURE = 0.6
DEFAULT_TIMEOUT_S = 60.0
REASONING_SETTINGS = ("default", "low", "high", "max", "off")

# role -> (default reasoning, replies in JSON mode). The interpreter's reply is parsed as one JSON object.
ROLE_DEFAULTS: dict[str, tuple[str, bool]] = {
    "planner": ("low", True),
    "npc": ("low", False),
    "narrator": ("low", False),
    "judge": ("high", False),
}


@dataclass(frozen=True)
class AgentProfile:
    """How one role is served. reasoning: default (send nothing), low | high | max (reasoning_effort), off."""

    model: str
    reasoning: str = "default"
    json_mode: bool = False
    temperature: float = DEFAULT_TEMPERATURE

    def __post_init__(self) -> None:
        if self.reasoning not in REASONING_SETTINGS:
            raise ValueError(f"reasoning {self.reasoning!r} is not one of {REASONING_SETTINGS}")


@dataclass(frozen=True)
class AgentSettings:
    """The provider's connection and a profile per role."""

    api_key: str
    base_url: str
    timeout_s: float
    profiles: dict[str, AgentProfile]

    def profile(self, role: str) -> AgentProfile:
        if role not in self.profiles:
            raise KeyError(f"no agent profile for role {role!r}; known roles: {sorted(self.profiles)}")
        return self.profiles[role]

    @property
    def models(self) -> list[str]:
        return sorted({p.model for p in self.profiles.values()})

    @classmethod
    def from_env(cls) -> "AgentSettings":
        """ZAI_MODEL sets every role's model; ZAI_MODEL_<ROLE> and ZAI_REASONING_<ROLE> override one role."""
        load_dotenv()
        api_key = os.environ.get("ZAI_API_KEY", "")
        if not api_key:
            raise RuntimeError("ZAI_API_KEY is not set. Put it in .env or export it in your shell.")
        model = os.environ.get("ZAI_MODEL", DEFAULT_MODEL)
        temperature = float(os.environ.get("ZAI_TEMPERATURE", str(DEFAULT_TEMPERATURE)))
        profiles = {
            role: AgentProfile(
                model=os.environ.get(f"ZAI_MODEL_{role.upper()}", model),
                reasoning=os.environ.get(f"ZAI_REASONING_{role.upper()}", reasoning),
                json_mode=json_mode,
                temperature=temperature,
            )
            for role, (reasoning, json_mode) in ROLE_DEFAULTS.items()
        }
        return cls(api_key=api_key, base_url=os.environ.get("ZAI_BASE_URL", ENDPOINTS["international"]),
                   timeout_s=float(os.environ.get("ZAI_TIMEOUT_S", str(DEFAULT_TIMEOUT_S))), profiles=profiles)
