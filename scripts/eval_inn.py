"""Evaluate the Blood Moon Inn against the real model (brief C8). Writes saves/evals/inn_<time>.md and .json.

    python scripts/eval_inn.py                         # everything: about 10 to 20 minutes
    python scripts/eval_inn.py --only interpreter facts --runs 1
    python scripts/eval_inn.py --only playthroughs --route-runs 1

Parts: interpreter (30 moments x runs), facts (15 sentences x runs), judgment (12 situations x runs),
agreement (the judgment situations with claims, each judged in a turn and in a witness call, D54),
reactions (8 NPC moments x runs, each checked by the reaction judge),
playthroughs (good, careless, chaos x route-runs). The leak check runs over every playthrough round.
Independent calls run in parallel threads. The last line printed is the one-line summary.
"""

import argparse
import datetime
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.agents.profiles import AgentSettings  # noqa: E402
from gm.agents.zhipu import ZhipuClient  # noqa: E402
from gm.core.storage import WORLDS, SessionFiles  # noqa: E402
from gm.engine.evals.evals import (  # noqa: E402
    FACT_SENTENCES,
    MOMENTS,
    REACTIONS,
    ROUTES,
    SITUATIONS,
    agreement_cases,
    fact_scores,
    run_agreement,
    run_fact_sentence,
    run_interpreter,
    run_reaction,
    run_route,
    run_situation,
)
from gm.engine.session.storage import load_social_world  # noqa: E402

PARTS = ("interpreter", "facts", "judgment", "agreement", "reactions", "playthroughs")


def pool_map(fn, items, workers=8):
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(fn, items))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", default=list(PARTS), choices=PARTS)
    parser.add_argument("--runs", type=int, default=3, help="runs per interpreter moment, fact sentence, situation")
    parser.add_argument("--route-runs", type=int, default=2)
    parser.add_argument("--keep-sessions", action="store_true", help="save each playthrough under saves/evals/")
    args = parser.parse_args()

    settings = AgentSettings.from_env()
    llm = ZhipuClient(settings)
    world = load_social_world(WORLDS["blood_moon"])
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
    report: dict = {"model": llm.model, "time": stamp, "runs": args.runs}
    summary: list[str] = []

    if "interpreter" in args.only:
        jobs = [m for m in MOMENTS for _ in range(args.runs)]
        results = pool_map(lambda m: run_interpreter(llm, world, m), jobs)
        passed = sum(r["pass"] for r in results)
        report["interpreter"] = results
        summary.append(f"interpreter {passed}/{len(results)}")
        for r in results:
            if not r["pass"]:
                print(f"  interpreter FAIL {r['id']}: {r.get('fields')} {json.dumps(r.get('reply'))[:200]}")

    if "facts" in args.only:
        jobs = [(n, text, wanted) for n, (text, wanted) in enumerate(FACT_SENTENCES) for _ in range(args.runs)]
        got = pool_map(lambda j: run_fact_sentence(llm, world, j[0], j[1]), jobs)
        pairs = [(g, j[2]) for g, j in zip(got, jobs, strict=False)]
        scores = fact_scores(pairs)
        report["facts"] = {"scores": scores, "items": [{"text": j[1], "wanted": j[2], "got": g}
                                                        for g, j in zip(got, jobs, strict=False)]}
        summary.append(f"facts P {scores['precision']:.2f} R {scores['recall']:.2f}")
        for g, j in zip(got, jobs, strict=False):
            if set(g) != set(j[2]):
                print(f"  facts MISS {j[1]!r}: wanted {j[2]} got {g}")

    if "judgment" in args.only:
        jobs = [s for s in SITUATIONS for _ in range(args.runs)]
        results = pool_map(lambda s: run_situation(llm, world, s), jobs)
        passed = sum(r["pass"] for r in results)
        report["judgment"] = results
        summary.append(f"judgment {passed}/{len(results)}")
        for r in results:
            if not r["pass"]:
                print(f"  judgment FAIL {r['id']}: {json.dumps(r.get('reply'))[:240]}")

    if "agreement" in args.only:
        jobs = [s for s in agreement_cases() for _ in range(args.runs)]
        results = pool_map(lambda s: run_agreement(llm, world, s), jobs)
        passed = sum(r["pass"] for r in results)
        report["agreement"] = results
        summary.append(f"turn and witness agree {passed}/{len(results)}")
        for r in results:
            if not r["pass"]:
                print(f"  agreement DIFF {r['id']}: turn {r.get('turn')} witness {r.get('witness')} "
                      f"{r.get('error', '')}")

    if "reactions" in args.only:
        jobs = [r for r in REACTIONS for _ in range(args.runs)]
        results = pool_map(lambda r: run_reaction(llm, world, r), jobs)
        passed = sum(r["pass"] for r in results)
        report["reactions"] = results
        summary.append(f"reactions {passed}/{len(results)}")
        for r in results:
            if not r["pass"]:
                why = (r.get("verdict") or {}).get("why", r.get("error", ""))
                print(f"  reactions FAIL {r['id']}: {r.get('problems')} {why[:200]}")

    if "playthroughs" in args.only:
        jobs = [(route, seed) for route in ROUTES for seed in range(1, args.route_runs + 1)]

        def play(job):
            route, seed = job
            folder = ROOT / "saves" / "evals"
            files = SessionFiles(f"inn_{route}_{seed}_{stamp}", folder) if args.keep_sessions else None
            return run_route(llm, world, route, seed, files)

        results = pool_map(play, jobs, workers=6)
        report["playthroughs"] = results
        leaks = sum(len(r["leaks"]) for r in results)
        p95 = max((r["latency_p95"] for r in results), default=0)
        parts = []
        for route in ROUTES:
            mine = [r for r in results if r["route"] == route]
            endings = ", ".join(str(r["ending"]) for r in mine)
            if ROUTES[route]["expect"]:
                parts.append(f"{route} {sum(r['reached'] for r in mine)}/{len(mine)} {ROUTES[route]['expect']}")
            else:
                parts.append(f"{route} [{endings}]")
        summary.append(f"leaks {leaks}, playthroughs: {'; '.join(parts)}, p95 {p95} s")
        for r in results:
            print(f"  route {r['route']} seed {r['seed']}: ending {r['ending']} in {r['rounds']} rounds, "
                  f"{r['calls_per_round']:.1f} calls/round, p50 {r['latency_p50']} s p95 {r['latency_p95']} s, "
                  f"fallbacks {r['fallbacks']}, invariants {len(r['invariant_failures'])}, leaks {r['leaks']}")

    line = ", ".join(summary)
    report["summary"] = line
    out = ROOT / "saves" / "evals"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"inn_{stamp}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (out / f"inn_{stamp}.md").write_text(f"# Blood Moon Inn evaluation\n\nModel `{llm.model}`, {stamp}\n\n"
                                         f"**{line}**\n\n```json\n{json.dumps(report, indent=1, default=str)[:60000]}"
                                         "\n```\n", encoding="utf-8")
    print(f"\nreport: saves/evals/inn_{stamp}.md")
    print(line)


if __name__ == "__main__":
    main()
