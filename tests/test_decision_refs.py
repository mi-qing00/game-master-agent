"""Decision IDs stay consistent across the code, the history and the current picture.

docs/decisions.md is the append-only history: every entry has a Status line. docs/architecture-decisions.md
is what holds today. These tests keep the two in step and stop code from citing a decision that does not
exist or was replaced.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "docs" / "decisions.md"
CURRENT = ROOT / "docs" / "architecture-decisions.md"
CODE_DIRS = ("gm", "scripts", "tests")
HEADING = re.compile(r"^## D(\d+)\b", re.M)
STATUS = re.compile(r"^\*\*Status:\*\* (.+)$", re.M)
CITATION = re.compile(r"\bD(\d{1,3})(?:\.\d+)?\b")

# Replaced decisions still cited in code, each with the change that removes the citation. Shrink, never grow.
REPLACED_BUT_CITED = {
    1: "the goblin engine, deleted in roadmap M1 (D55)",
    35: "the reaction judge, replaced by the round auditor (D62)",
}


def _entries() -> dict[int, str]:
    """Decision number -> its Status line."""
    text = LOG.read_text(encoding="utf-8")
    headings = list(HEADING.finditer(text))
    entries = {}
    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        status = STATUS.search(text, match.end(), end)
        assert status, f"D{match.group(1)} has no Status line"
        entries[int(match.group(1))] = status.group(1)
    return entries


def _cited_in_code() -> dict[int, set[str]]:
    cited: dict[int, set[str]] = {}
    files = [ROOT / "cli.py"] + [p for d in CODE_DIRS for p in (ROOT / d).rglob("*.py")]
    for path in files:
        if path.name == Path(__file__).name:
            continue
        for number in CITATION.findall(path.read_text(encoding="utf-8")):
            cited.setdefault(int(number), set()).add(str(path.relative_to(ROOT)))
    return cited


def test_every_decision_has_a_status_and_numbers_have_no_gaps():
    entries = _entries()
    assert sorted(entries) == list(range(1, max(entries) + 1))


def test_code_cites_only_decisions_that_exist():
    entries = _entries()
    missing = {n: files for n, files in _cited_in_code().items() if n not in entries}
    assert not missing, f"code cites decisions that do not exist: {missing}"


def test_code_does_not_cite_replaced_decisions():
    entries = _entries()
    stale = {n: files for n, files in _cited_in_code().items()
             if entries.get(n, "").startswith("Replaced") and n not in REPLACED_BUT_CITED}
    assert not stale, f"code cites replaced decisions: {stale}"


def test_the_allowlist_only_holds_decisions_that_are_still_cited_and_replaced():
    entries, cited = _entries(), _cited_in_code()
    for number in REPLACED_BUT_CITED:
        assert entries[number].startswith("Replaced"), f"D{number} is no longer replaced: drop it from the list"
        assert number in cited, f"D{number} is no longer cited: drop it from the list"


def test_every_decision_in_force_is_in_the_current_picture():
    current = {int(n) for n in CITATION.findall(CURRENT.read_text(encoding="utf-8"))}
    in_force = {n for n, status in _entries().items() if not status.startswith("Replaced")}
    assert not in_force - current, f"missing from architecture-decisions.md: {sorted(in_force - current)}"
