"""Play the game in the terminal, with the agent's decisions shown under each story line.

    python cli.py              # resume session "demo", or start it if it does not exist
    python cli.py --new        # delete session "demo" and start over
    python cli.py --quiet      # story only, hide the model and engine trace

Inside the game: type what you want to do in plain words.
    /state   show the current scene again      /quit   leave (progress is already saved)
"""

import argparse
import shutil
import sys

from gm.agent import Agent, TurnOutcome
from gm.config import Settings
from gm.llm import NARRATE, ZhipuClient, parse_action
from gm.storage import SessionFiles, load_world

USE_COLOR = sys.stdout.isatty()


def paint(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


DIM, CYAN, GREEN, RED, YELLOW, BOLD = "2", "36", "32", "31", "33", "1"


def print_trace(outcome: TurnOutcome) -> None:
    """Interleave what the model asked for with what the engine did about it."""
    steps = iter(outcome.event.steps)
    for number, call in enumerate(outcome.trace, start=1):
        timing = paint(f"({call.get('latency_ms', 0)} ms)", DIM) if "latency_ms" in call else ""
        if "error" in call:
            print(paint(f"  [model {number}] ERROR {call['error']}", RED))
            continue
        if call.get("format_error"):
            print(paint(f"  [model {number}] unreadable reply: {call['format_error']}", RED), timing)
            continue
        proposal, _ = parse_action(call["raw"])
        assert proposal is not None
        if call.get("refused"):
            print(paint(f"  [model {number}] asked for a 4th tool; refused, told to narrate", YELLOW), timing)
            continue
        if proposal["action"] == NARRATE:
            print(paint(f"  [model {number}] narrates", CYAN), timing)
            continue
        print(paint(f"  [model {number}] calls {proposal['action']} {proposal['argument']}", CYAN), timing)
        step = next(steps)
        result = step.player.result
        if result.ok:
            print(paint(f"  [engine]  LEGAL   {result.message}", GREEN))
        else:
            print(paint(f"  [engine]  ILLEGAL {result.reason}: {result.message}", RED))
        for monster in step.monsters:
            print(paint(f"  [{monster.actor}]  {monster.result.message}", YELLOW))
    if outcome.narration_source == "fallback":
        print(paint("  [agent]   model gave no usable narration; using the engine's own words", YELLOW))


def main() -> None:
    parser = argparse.ArgumentParser(description="Game Master Agent")
    parser.add_argument("--session", default="demo")
    parser.add_argument("--new", action="store_true", help="delete this session and start over")
    parser.add_argument("--quiet", action="store_true", help="hide the agent trace")
    args = parser.parse_args()

    settings = Settings.from_env()
    world = load_world()
    files = SessionFiles(args.session)
    if args.new and files.folder.exists():
        shutil.rmtree(files.folder)

    agent = Agent(world, files, ZhipuClient(settings), max_tool_calls=settings.max_tool_calls)
    print(paint(f"Model: {settings.model}   Session: {args.session}   Saves: {files.folder}", DIM))
    print()
    print(agent.opening_scene())

    while True:
        try:
            player_input = input(paint("\n> ", BOLD)).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not player_input:
            continue
        if player_input == "/quit":
            break
        if player_input == "/state":
            print(agent.opening_scene().split("\n", 1)[1])
            continue

        outcome = agent.run_turn(player_input)
        if not args.quiet:
            print_trace(outcome)
        print()
        print(outcome.narration)

        status = agent.game.observe()["status"]
        if status != "playing":
            print()
            print(paint("You have won!" if status == "won" else "You have fallen. Start over with --new.", BOLD))
            break
    print(paint("Progress saved.", DIM))


if __name__ == "__main__":
    main()
