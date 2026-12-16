"""Rebuild or print the readable transcript of a session from its event log.

    python scripts/show_log.py                  # rewrite saves/demo/transcript.md from events.jsonl
    python scripts/show_log.py --event 3        # print turn 3 to the terminal
    python scripts/show_log.py --session other  # another session

The transcript is normally written automatically while you play; use this after
changing the transcript format, or to read one turn without opening a file.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.core.config import load_dotenv  # noqa: E402
from gm.core.storage import SessionFiles  # noqa: E402
from gm.tool_engine.prompts import build_system_prompt  # noqa: E402
from gm.tool_engine.storage import load_world, read_events  # noqa: E402
from gm.tool_engine.transcript import rebuild_transcript, render_event, transcript_path  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", default="demo")
    parser.add_argument("--event", type=int, help="turn number to print (1 = first)")
    args = parser.parse_args()

    load_dotenv()
    files = SessionFiles(args.session)
    if not files.events_path.exists():
        sys.exit(f"No event log at {files.events_path}. Play a turn first.")

    if args.event is not None:
        events = read_events(files.events_path)
        if not 1 <= args.event <= len(events):
            sys.exit(f"Turn {args.event} does not exist; this session has {len(events)}.")
        print(render_event(events[args.event - 1]))
        return

    import os

    prompt = build_system_prompt(load_world(), int(os.environ.get("GM_MAX_TOOL_CALLS", "3")))
    count = rebuild_transcript(files, prompt, os.environ.get("ZAI_MODEL", "glm-5.3-flash"))
    print(f"Wrote {count} turns to {transcript_path(files)}")


if __name__ == "__main__":
    main()
