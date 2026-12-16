"""Settings read from environment variables, with a .env file as a fallback.

.env lives in the project root and is listed in .gitignore, so the API key
never reaches GitHub. Variables already set in the shell take priority.
"""

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

ENDPOINTS = {
    "international": "https://api.z.ai/api/paas/v4",
    "mainland": "https://open.bigmodel.cn/api/paas/v4",
}


def load_dotenv(path: Path = PROJECT_ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    model: str
    max_tool_calls: int
    temperature: float
    timeout_s: float
    reasoning: dict[str, str]

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        api_key = os.environ.get("ZAI_API_KEY", "")
        if not api_key:
            raise RuntimeError("ZAI_API_KEY is not set. Put it in .env or export it in your shell.")
        return cls(
            api_key=api_key,
            base_url=os.environ.get("ZAI_BASE_URL", ENDPOINTS["international"]),
            model=os.environ.get("ZAI_MODEL", "glm-5.3-flash"),
            max_tool_calls=int(os.environ.get("GM_MAX_TOOL_CALLS", "3")),
            temperature=float(os.environ.get("ZAI_TEMPERATURE", "0.6")),
            timeout_s=float(os.environ.get("ZAI_TIMEOUT_S", "60")),
            # Per-role reasoning: default | low | high | max | off. See scripts/benchmark_reasoning.py.
            reasoning={
                "planner": os.environ.get("ZAI_REASONING_PLANNER", "low"),
                "npc": os.environ.get("ZAI_REASONING_NPC", "low"),
                "narrator": os.environ.get("ZAI_REASONING_NARRATOR", "low"),
                "epilogue": os.environ.get("ZAI_REASONING_EPILOGUE", "low"),
                "judge": os.environ.get("ZAI_REASONING_JUDGE", "high"),
            },
        )
