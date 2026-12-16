"""Check a session's narration against the engine's record.

    python scripts/check_consistency.py                  # session "demo"
    python scripts/check_consistency.py --session other

Writes saves/<session>/consistency.md and prints a one-line summary.
Exit code 1 if any contradiction (severity "error") was found.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.core.storage import SessionFiles  # noqa: E402
from gm.tool_engine.checks import check_session, report  # noqa: E402
from gm.tool_engine.storage import load_world, read_events  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", default="demo")
    args = parser.parse_args()

    files = SessionFiles(args.session)
    events = read_events(files.events_path)
    if not events:
        sys.exit(f"No events in {files.events_path}. Play a game first.")
    findings = check_session(load_world(), events)
    turns = sum(1 for e in events if e.player_input != "(epilogue)")
    out = files.folder / "consistency.md"
    out.write_text(report(findings, turns), encoding="utf-8")
    errors = sum(1 for f in findings if f.severity == "error")
    print(f"{turns} turns checked: {errors} contradictions, {len(findings) - errors} style issues. Report: {out}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
