"""Does the planner read player intent correctly, and does the reasoning setting matter?

    python scripts/eval_planner.py --settings low                 # 34 cases x 3 runs, about 6 to 9 minutes
    python scripts/eval_planner.py --settings low --only literal context
    python scripts/eval_planner.py --settings default low --runs 5

Rebuilds exact game moments from the playtests (controls, illegal requests, exact plans,
context follow-ups, literal translation) plus held-out paraphrases written after the prompt.
A case passes when the action names are acceptable and, where the case has a check, the
arguments are right too (the dialogue act, no item spent). Whole-turn cases run the real
planner loop with the engine. Writes saves/evals/planner_<time>.md with every raw reply."""

import argparse
import datetime
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.core.config import Settings  # noqa: E402
from gm.core.llm import ZhipuClient  # noqa: E402
from gm.tool_engine.evals import CASES, run_case  # noqa: E402
from gm.tool_engine.storage import load_world  # noqa: E402


def describe(result: dict) -> str:
    """The action, plus the dialogue act of any conversation, so a wrong argument is visible."""
    proposals = result.get("proposals") or []
    acts = [p.get("argument", {}).get("dialogue") for p in proposals if p.get("action") == "interact"]
    if not acts and result["action"] == "interact":
        from gm.tool_engine.prompts import parse_action
        proposal, _ = parse_action(result["raw"])
        acts = [(proposal or {}).get("argument", {}).get("dialogue")]
    return result["action"] + (f" [{', '.join(str(a) for a in acts)}]" if acts else "")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--settings", nargs="+", default=["default", "low"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", nargs="*", default=None, help="case kinds to run, e.g. literal context")
    args = parser.parse_args()
    cases = [c for c in CASES if args.only is None or c.kind in args.only]

    base = Settings.from_env()
    world = load_world()
    table: dict[str, dict[str, list[dict]]] = {}
    for setting in args.settings:
        client = ZhipuClient(replace(base, reasoning={"planner": setting}))
        for case in cases:
            table.setdefault(case.name, {})[setting] = run_case(client, world, case, args.runs)
            shown = " ".join(f"{r['action']}->{r['engine']}" for r in table[case.name][setting])
            print(f"  {setting:8} {case.name:22} {shown}")

    header = "| Case | Kind | Player says | Acceptable | " + " | ".join(args.settings) + " |"
    lines = ["# Planner intent evaluation", "",
             f"Model `{base.model}` · {args.runs} runs per case and setting · "
             f"{datetime.datetime.now():%Y-%m-%d %H:%M}", "", header,
             "| --- | --- | --- | --- | " + " | ".join("---" for _ in args.settings) + " |"]
    totals = {s: [0, 0] for s in args.settings}
    for case in cases:
        cells = []
        for setting in args.settings:
            results = table[case.name][setting]
            passed = sum(r["ok"] for r in results)
            totals[setting][0] += passed
            totals[setting][1] += len(results)
            wrong = sorted({describe(r) for r in results if not r["ok"]})
            engine = sorted({r["engine"] for r in results})
            cell = f"{passed}/{len(results)}" + (f" (chose {', '.join(wrong)})" if wrong else "")
            cells.append(cell + f"<br>engine: {', '.join(engine)}")
        acceptable = ", ".join(sorted(case.acceptable))
        said = case.player_input.replace("|", "/")
        kind = case.kind + (" (held out)" if case.held_out else "")
        lines.append(f"| {case.name} | {kind} | {said} | {acceptable} | " + " | ".join(cells) + " |")
    lines.append("| **Total** | | | | " + " | ".join(f"**{p}/{n}**" for p, n in totals.values()) + " |")
    lines += ["", "## Raw replies", ""]
    for case in cases:
        lines.append(f"### {case.name}: \"{case.player_input}\"")
        for setting in args.settings:
            for r in table[case.name][setting]:
                mark = "pass" if r["ok"] else "FAIL"
                lines.append(f"- `{setting}` {mark} · engine `{r['engine']}` · {r['latency_ms']} ms: "
                             f"`{' '.join(r['raw'].split())[:400]}`")
        lines.append("")

    out = ROOT / "saves" / "evals" / f"planner_{datetime.datetime.now():%Y%m%d_%H%M%S}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print()
    for setting in args.settings:
        by_kind: dict[str, list[int]] = {}
        for case in cases:
            results = table[case.name][setting]
            bucket = by_kind.setdefault("held out" if case.held_out else case.kind, [0, 0])
            bucket[0] += sum(r["ok"] for r in results)
            bucket[1] += len(results)
        passed, total = totals[setting]
        parts = ", ".join(f"{kind} {p}/{n}" for kind, (p, n) in by_kind.items())
        print(f"{setting:8} {passed}/{total} correct ({parts})")
    print(f"Report: {out}")


if __name__ == "__main__":
    main()
