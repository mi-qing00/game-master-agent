"""Token use and time per agent role and model, totalled from call records (what a session or eval cost).

A provider may not report tokens; such calls are counted apart, so a total is never silently too low.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from gm.agents.harness import CallRecord

UNKNOWN_MODEL = "unknown"


@dataclass
class Tally:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls_without_tokens: int = 0
    latency_ms: int = 0

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class Usage:
    """Totals keyed by (role, model)."""

    def __init__(self) -> None:
        self.by_role_model: dict[tuple[str, str], Tally] = {}

    def add(self, record: CallRecord) -> None:
        tally = self.by_role_model.setdefault((record.role, record.model or UNKNOWN_MODEL), Tally())
        tally.calls += 1
        tally.latency_ms += record.latency_ms
        if record.prompt_tokens is None and record.completion_tokens is None:
            tally.calls_without_tokens += 1
            return
        tally.prompt_tokens += record.prompt_tokens or 0
        tally.completion_tokens += record.completion_tokens or 0

    def add_all(self, records: Iterable[CallRecord]) -> None:
        for record in records:
            self.add(record)

    def total(self) -> Tally:
        total = Tally()
        for tally in self.by_role_model.values():
            total.calls += tally.calls
            total.prompt_tokens += tally.prompt_tokens
            total.completion_tokens += tally.completion_tokens
            total.calls_without_tokens += tally.calls_without_tokens
            total.latency_ms += tally.latency_ms
        return total

    def summary(self) -> str:
        """One line per role and model, then the total; tokens a provider did not report are named, not zero."""
        lines = [_line(f"{role} ({model})", tally) for (role, model), tally in sorted(self.by_role_model.items())]
        return "\n".join([*lines, _line("total", self.total())])


def _line(label: str, tally: Tally) -> str:
    missing = f", {tally.calls_without_tokens} without token counts" if tally.calls_without_tokens else ""
    return (f"{label}: {tally.calls} calls, {tally.tokens} tokens ({tally.prompt_tokens} in, "
            f"{tally.completion_tokens} out){missing}, {tally.latency_ms / 1000:.1f} s")
