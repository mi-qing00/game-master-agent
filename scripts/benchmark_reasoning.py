"""Measure how the reasoning setting affects each role's speed and output.

    python scripts/benchmark_reasoning.py            # 2 runs per setting, about 1 to 2 minutes
    python scripts/benchmark_reasoning.py --runs 1

Sends the same planner and narrator prompts with each reasoning setting and prints
latency, reasoning length and whether the reply was usable. Put the winners in .env:
ZAI_REASONING_PLANNER=..., ZAI_REASONING_NARRATOR=..., ZAI_REASONING_NPC=...
"""

import argparse
import statistics
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.core.config import Settings  # noqa: E402
from gm.core.llm import ZhipuClient  # noqa: E402
from gm.tool_engine.engine import Game  # noqa: E402
from gm.tool_engine.prompts import (  # noqa: E402
    build_narrator_prompt,
    build_planner_prompt,
    narrator_message,
    parse_action,
    planner_turn_message,
)
from gm.tool_engine.storage import load_world, new_state  # noqa: E402
from gm.tool_engine.views import narrator_scene, planner_view, story_beats  # noqa: E402

SETTINGS = ["default", "low", "high", "off"]


def prompts(world):
    game = Game(world, new_state(world, "bench"))
    planner = [
        {"role": "system", "content": build_planner_prompt(world, 3)},
        {"role": "user",
         "content": planner_turn_message("walk over to the merchant", planner_view(game.observe(), 3), [])},
    ]
    step = game.act({"action": "move", "argument": {"to": "merchant"}})
    narrator = [
        {"role": "system", "content": build_narrator_prompt(world)},
        {"role": "user", "content": narrator_message("walk over to the merchant", story_beats(world, [step]), [],
                                                     narrator_scene(world, game.observe(), True), [], None)},
    ]
    return {"planner": planner, "narrator": narrator}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=2)
    args = parser.parse_args()

    base = Settings.from_env()
    world = load_world()
    cases = prompts(world)
    print(f"{'role':9} {'setting':8} {'latency s':>10} {'reasoning chars':>16}  usable  note")
    for role, messages in cases.items():
        for setting in SETTINGS:
            client = ZhipuClient(replace(base, reasoning={role: setting}))
            times, reasoning, usable, note = [], [], 0, ""
            for _ in range(args.runs):
                try:
                    reply = client.reply(messages, role=role)
                except Exception as exc:
                    note = f"{type(exc).__name__}: {str(exc)[:60]}"
                    break
                times.append(reply.latency_ms / 1000)
                reasoning.append(len(reply.reasoning or ""))
                ok = parse_action(reply.text)[0] is not None if role == "planner" else bool(reply.text.strip())
                usable += ok
                if reply.extra.get("reasoning_setting_rejected"):
                    note = "setting rejected by the API, ran without it"
            if times:
                print(f"{role:9} {setting:8} {statistics.mean(times):10.1f} {statistics.mean(reasoning):16.0f}  "
                      f"{usable}/{len(times)}    {note}")
            else:
                print(f"{role:9} {setting:8} {'-':>10} {'-':>16}  -       {note}")


if __name__ == "__main__":
    main()
