"""The planner's plan, held to in code.

The planner's first reply lists the turn's actions as entries such as
{"action": "move", "target": "gate"}. Each later tool call must be the next entry, or the
one fix the engine suggested after a refusal (walking up to an out-of-reach target).
Anything else is sent back unrun. This keeps the model from adding actions the player did
not ask for, however well it argues that they "serve" the request.
"""

from typing import Any

# Which argument of each tool names its subject.
SUBJECT = {"move": ("to", "direction"), "attack": ("target",), "interact": ("target",), "use_item": ("item",)}


def parse_entries(plan: Any) -> list[dict[str, Any]] | None:
    """Entries if every one is an object with an "action", else None (the plan cannot be checked)."""
    if not isinstance(plan, list) or not all(isinstance(e, dict) and isinstance(e.get("action"), str) for e in plan):
        return None
    return [dict(e) for e in plan]


def describe(entry: dict[str, Any]) -> str:
    """{"action": "use_item", "item": "gold", "target": "merchant"} -> "use_item gold on merchant"."""
    action = entry.get("action", "?")
    if action == "use_item":
        text = f"use_item {entry.get('item', '?')}"
        return text + (f" on {entry['target']}" if entry.get("target") else "")
    if action == "move":
        return f"move to {entry.get('target', '?')}"
    return f"{action} {entry['target']}" if entry.get("target") else action


def _norm(value: Any) -> str:
    return str(value).strip().lower() if value is not None else ""


def matches(entry: dict[str, Any], proposal: dict[str, Any]) -> bool:
    """Same tool, and the same subject when the entry names one."""
    action = proposal.get("action")
    if entry.get("action") != action:
        return False
    argument = proposal.get("argument") or {}
    subject = next((argument.get(k) for k in SUBJECT.get(action, ()) if argument.get(k) is not None), None)
    wanted = entry.get("item") if action == "use_item" else entry.get("target")
    if wanted is not None and _norm(wanted) != _norm(subject):
        return False
    if action == "use_item" and entry.get("target") is not None:
        return _norm(entry["target"]) == _norm(argument.get("target"))
    return True


class PlanTracker:
    """Where the turn is in its plan. One fix per entry, and only the fix the engine suggested."""

    def __init__(self, entries: list[dict[str, Any]]) -> None:
        self.entries = entries
        self.cursor = 0
        self.fix: dict[str, Any] | None = None
        self.fixed: set[int] = set()

    @property
    def remaining(self) -> list[dict[str, Any]]:
        return self.entries[self.cursor:]

    def accepts(self, proposal: dict[str, Any]) -> str | None:
        """"entry", "fix", or None when the call is not in the plan."""
        if self.fix is not None and matches({"action": self.fix["action"],
                                             "target": self.fix["argument"].get("to")}, proposal):
            return "fix"
        if self.cursor < len(self.entries) and matches(self.entries[self.cursor], proposal):
            return "entry"
        return None

    def record(self, kind: str, ok: bool, fix: dict[str, Any] | None) -> None:
        """Move on after a call. A refused entry with a suggested fix stays current, once."""
        if kind == "fix":
            self.fix = None  # the entry it served is still current: call it again
            return
        if not ok and fix is not None and self.cursor not in self.fixed:
            self.fixed.add(self.cursor)
            self.fix = fix
            return
        self.fix = None
        self.cursor += 1

    def expected(self) -> str:
        options = []
        if self.cursor < len(self.entries):
            options.append(f"the next plan entry ({describe(self.entries[self.cursor])})")
        if self.fix is not None:
            options.append(f"the engine's suggested fix (move to {self.fix['argument'].get('to')})")
        return " or ".join(options) or "nothing: every plan entry has been called"
