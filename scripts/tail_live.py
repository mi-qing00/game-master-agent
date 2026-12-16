"""Follow a session's live system log from a second terminal, like `tail -f` but formatted.

    python scripts/tail_live.py              # session "demo"
    python scripts/tail_live.py --session x  # another session
    python scripts/tail_live.py --all        # print the whole log so far first

Press Ctrl-C to stop. Works while the game runs in another terminal, and after a crash.
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gm.core.live import format_record  # noqa: E402
from gm.core.storage import SessionFiles  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Follow the live system log")
    parser.add_argument("--session", default="demo")
    parser.add_argument("--all", action="store_true", help="print existing records first")
    args = parser.parse_args()

    path = SessionFiles(args.session).live_path
    print(f"Following {path} (Ctrl-C to stop)")
    while not path.exists():
        time.sleep(0.5)
    with open(path, encoding="utf-8") as f:
        if not args.all:
            f.seek(0, 2)  # start at the end, like tail -f
        try:
            while True:
                line = f.readline()
                if not line:
                    time.sleep(0.2)
                    continue
                if line.strip():
                    print(format_record(json.loads(line)), flush=True)
        except KeyboardInterrupt:
            print()


if __name__ == "__main__":
    main()
