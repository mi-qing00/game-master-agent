"""Replay a recorded Blood Moon Inn session from its logged model replies and dice, round by round.

Why: the brief's "Done when" asks that a recorded session replays identically. Each round starts from its
logged state_before, so a difference points at the round that changed.

    python scripts/replay_inn.py saves/sample_inn
    python scripts/replay_inn.py docs/samples/inn
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gm.core.storage import WORLDS  # noqa: E402
from gm.engine.session.loop import replay_round  # noqa: E402
from gm.engine.session.storage import load_social_world, read_social_events  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="a session folder holding events.jsonl")
    parser.add_argument("--world", default="blood_moon", choices=sorted(WORLDS))
    args = parser.parse_args()
    world = load_social_world(WORLDS[args.world])
    events = read_social_events(args.folder / "events.jsonl")
    recorded = events[0].state_before.world_version if events else None
    if recorded is not None and recorded != world.world_version:
        # A replay compares the engine against itself on the same story; another world version differs by design.
        print(f"{args.folder} was recorded on {world.world_id} v{recorded}; the world file is now "
              f"v{world.world_version}. Record the session again to compare.")
        return 2
    failed = 0
    for event in events:
        problems = replay_round(world, event)
        failed += bool(problems)
        print(f"round {event.round}: " + ("identical" if not problems else "; ".join(problems)))
    print(f"{len(events) - failed}/{len(events)} rounds replay identically")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
