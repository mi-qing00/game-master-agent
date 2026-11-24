"""Does the planner read player intent correctly, and does the reasoning setting matter?

    python scripts/eval_planner.py                          # default vs low, 3 runs each, about 2 to 3 minutes
    python scripts/eval_planner.py --settings low --runs 5

Rebuilds 9 exact game moments (2 real playtest failures, 1 similar question, 6 controls),
asks the planner for its first action several times per setting, and reports how often
it chose an acceptable action. Writes saves/evals/planner_<time>.md with every raw reply.
"""

import argparse
import datetime
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.config import Settings  # noqa: E402
from gm.evals import CASES, run_case  # noqa: E402
from gm.llm import ZhipuClient  # noqa: E402
from gm.storage import load_world  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--settings", nargs="+", default=["default", "low"])
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()

    base = Settings.from_env()
    world = load_world()
    table: dict[str, dict[str, list[dict]]] = {}
    for setting in args.settings:
        client = ZhipuClient(replace(base, reasoning={"planner": setting}))
        for case in CASES:
            table.setdefault(case.name, {})[setting] = run_case(client, world, case, args.runs)
            print(f"  {setting:8} {case.name:24} " + " ".join(r["action"] for r in table[case.name][setting]))

    header = "| Case | Kind | Acceptable | " + " | ".join(args.settings) + " |"
    lines = ["# Planner intent evaluation", "",
             f"Model `{base.model}` · {args.runs} runs per case and setting · "
             f"{datetime.datetime.now():%Y-%m-%d %H:%M}", "", header,
             "| --- | --- | --- | " + " | ".join("---" for _ in args.settings) + " |"]
    totals = {s: [0, 0] for s in args.settings}
    for case in CASES:
        cells = []
        for setting in args.settings:
            results = table[case.name][setting]
            passed = sum(r["ok"] for r in results)
            totals[setting][0] += passed
            totals[setting][1] += len(results)
            wrong = sorted({r["action"] for r in results if not r["ok"]})
            cells.append(f"{passed}/{len(results)}" + (f" (chose {', '.join(wrong)})" if wrong else ""))
        acceptable = ", ".join(sorted(case.acceptable))
        lines.append(f"| {case.name} | {case.kind} | {acceptable} | " + " | ".join(cells) + " |")
    lines.append("| **Total** | | | " + " | ".join(f"**{p}/{n}**" for p, n in totals.values()) + " |")
    lines += ["", "## Raw replies", ""]
    for case in CASES:
        lines.append(f"### {case.name}: \"{case.player_input}\"")
        for setting in args.settings:
            for r in table[case.name][setting]:
                mark = "pass" if r["ok"] else "FAIL"
                lines.append(f"- `{setting}` {mark} {r['latency_ms']} ms: `{r['raw'].strip()[:200]}`")
        lines.append("")

    out = ROOT / "saves" / "evals" / f"planner_{datetime.datetime.now():%Y%m%d_%H%M%S}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print()
    for setting, (passed, total) in totals.items():
        print(f"{setting:8} {passed}/{total} correct")
    print(f"Report: {out}")


if __name__ == "__main__":
    main()
