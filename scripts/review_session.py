"""Review a played Blood Moon Inn session: did each NPC reaction make sense? (D35)

Replays every round from its log to rebuild the exact prompt each NPC saw, then asks the reaction judge four
questions per NPC turn: does it follow from what the NPC knows, did it leak anything kept, did it use
knowledge it does not have, and did it move the story. Writes review.md into the session folder.

    python scripts/review_session.py saves/inn
    python scripts/review_session.py saves/inn --rounds 1 2
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gm.agents.profiles import AgentSettings  # noqa: E402
from gm.agents.zhipu import ZhipuClient  # noqa: E402
from gm.core.storage import WORLDS  # noqa: E402
from gm.engine.evals.review import CannotReview, judge_turns, npc_turns, report  # noqa: E402
from gm.engine.session.storage import load_social_world, read_social_events  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="a session folder holding events.jsonl")
    parser.add_argument("--world", default="blood_moon", choices=sorted(WORLDS))
    parser.add_argument("--rounds", type=int, nargs="*", help="only these rounds")
    args = parser.parse_args()
    world = load_social_world(WORLDS[args.world])
    events = [e for e in read_social_events(args.folder / "events.jsonl")
              if not args.rounds or e.round in args.rounds]
    turns = []
    for event in events:
        try:
            turns += npc_turns(world, event)
        except CannotReview as exc:
            print(f"skipped: {exc}")
    if not turns:
        print("nothing to review")
        return 1
    judge_turns(ZhipuClient(AgentSettings.from_env()), turns)
    text = report(turns)
    (args.folder / "review.md").write_text(text, encoding="utf-8")
    for t in turns:
        mark = ", ".join(t.flags) or "ok"
        why = t.verdict.why if t.verdict else ""
        print(f"round {t.round} {t.npc:<10} {t.why.split(':')[0]:<9} {mark:<28} {why[:100]}")
    print(f"\n{sum(1 for t in turns if t.flags)}/{len(turns)} NPC turns flagged; full review: {args.folder}/review.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
