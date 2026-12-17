"""What the terminal shows while a round runs, at three levels (D44, D43.11). Each level is a live-log
listener (Strategy), so the game loop knows nothing about how much of itself is shown.

    story   the story only: no engine lines while the round runs
    demo    one line per agent call and what came of it, the deeds the engine allowed or refused, the
            rules that fired and the ending: enough to watch the agents work, short enough to present
    debug   every live record, as it happens (the engine's full trace)
"""

from typing import Any

from gm.core import terminal as term
from gm.core.live import ENGINE, NOTICE, format_record

LEVELS = ("story", "demo", "debug")
ROLE_NAMES = {"planner": "interpreter", "npc": "npc", "narrator": "narrator"}
MARK = {"ok": "✓", "retried": "↺", "default": "✗", "timeout": "✗", "error": "✗"}


class StoryPrinter:
    def __call__(self, record: dict[str, Any]) -> None:
        return None


class DebugPrinter:
    """Every record but notices and saves (the player sees those after the round)."""

    def __call__(self, record: dict[str, Any]) -> None:
        source = record["source"]
        if source in (NOTICE, "save"):
            return
        role = {"turn": "header", "planner": "agent", "npc": "agent", "narrator": "agent"}.get(source, "log")
        if source == ENGINE and "REFUSED" in record["text"]:
            role = "error"
        for line in format_record(record).split("\n"):
            print(term.log("  " + line, role), flush=True)


class DemoPrinter:
    """One short line per thing worth showing an audience."""

    def __call__(self, record: dict[str, Any]) -> None:
        line = self.line(record)
        if line:
            text, role = line
            print(term.log("  " + text, role), flush=True)

    def line(self, record: dict[str, Any]) -> tuple[str, str] | None:
        source, data = record["source"], record.get("data") or {}
        if source in ROLE_NAMES:
            return self._call(source, data)
        if source == ENGINE:
            return self._engine(data.get("record") or {})
        if source == "turn" and "model_calls" in data:
            return f"── {data['model_calls']} model calls, {data['seconds']:.1f} s", "log"
        return None

    @staticmethod
    def _call(source: str, data: dict[str, Any]) -> tuple[str, str]:
        outcome = data.get("outcome", "ok")
        who = data.get("actor", "")
        name = ROLE_NAMES[source] if source != "npc" else who
        why = data.get("why", "")
        reason = why.split(":")[0] if source == "npc" else ""
        head = f"{MARK.get(outcome, '?')} {name:<12} {reason:<10} {data.get('latency_ms', 0) / 1000:4.1f} s"
        if outcome == "retried":
            return f"{head}  sent back once: {_short(data.get('error'))}", "agent"
        if outcome != "ok":
            return f"{head}  {outcome}: {_short(data.get('error'))}", "error"
        return head, "agent"

    @staticmethod
    def _engine(r: dict[str, Any]) -> tuple[str, str] | None:
        kind = r.get("kind")
        if kind == "interpreter":
            deed = r.get("command") or ("walk to " + r["move"] if r.get("move") else r.get("reading"))
            lines = len(r.get("lines") or [])
            said = f", {lines} line{'s' if lines != 1 else ''}" if lines else ""
            return f"  reading: {deed}{said}", "log"
        if kind == "verdict" and r.get("command") not in ("talk", "move"):
            if r.get("ok"):
                return f"  engine: {r['actor']} {r['command']} ✓", "ok"
            return f"  engine: {r['actor']} {r['command']} refused: {_short(r.get('message'))}", "error"
        if kind == "rule" and "who" not in r:
            return f"  rule: {r['rule']}", "ok"
        if kind == "ending":
            return f"  ending: {r['ending']}", "header"
        return None


def _short(text: Any, limit: int = 90) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def printer(level: str) -> Any:
    return {"story": StoryPrinter, "demo": DemoPrinter, "debug": DebugPrinter}[level]()
