"""Play the game in the terminal, with the agent's decisions shown under each line of story.

    python cli.py              # resume session "demo", or start it if it does not exist
    python cli.py --new        # delete session "demo" and start over
    python cli.py --quiet      # hide the model and engine trace (notices and story only)

Inside the game: type what you want to do in plain words.
    /state   show the current scene again      /quit   leave (progress is already saved)

Every turn is also written to saves/<session>/transcript.md: what the model was given,
its reasoning and replies, and how the engine responded.
"""

import argparse
import json
import shutil
import sys

from gm.agent import Agent, TurnOutcome
from gm.config import Settings
from gm.llm import DONE, NARRATE, ZhipuClient, parse_action
from gm.storage import SessionFiles, WorldMismatchError, load_world
from gm.transcript import transcript_path

USE_COLOR = sys.stdout.isatty()
DIM, CYAN, GREEN, RED, YELLOW, MAGENTA, BOLD = "2", "36", "32", "31", "33", "35", "1"


def paint(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def print_trace(outcome: TurnOutcome) -> None:
    """Interleave what each model role did with what the engine did about it."""
    steps = iter(outcome.event.steps)
    for call in outcome.trace:
        role = call.get("role", "planner")
        timing = paint(f"({call.get('latency_ms', 0)} ms)", DIM) if "latency_ms" in call else ""
        if "error" in call:
            print(paint(f"  [error]    {call['error']}", RED))
            continue
        if role == "npc":
            print(paint(f"  [{call.get('npc')} voice] replies in character", CYAN), timing)
            continue
        if role in ("narrator", "epilogue"):
            print(paint(f"  [{role}] writes", CYAN), timing)
            continue
        if call.get("format_error"):
            print(paint(f"  [planner]  unreadable reply: {call['format_error']}", RED), timing)
            continue
        proposal, _ = parse_action(call["raw"])
        assert proposal is not None
        if call.get("refused"):
            print(paint(f"  [planner]  wanted {proposal['action']}, refused: {call['refused']}", YELLOW), timing)
            continue
        if proposal["action"] in (DONE, NARRATE):
            print(paint(f"  [planner]  done{_intent(call['raw'])}", CYAN), timing)
            continue
        intent = _intent(call["raw"])
        print(paint(f"  [planner]  {proposal['action']} {proposal['argument']}{intent}", CYAN), timing)
        step = next(steps)
        result = step.player.result
        if result.ok:
            print(paint(f"  [engine]   LEGAL   {result.message}", GREEN))
        else:
            print(paint(f"  [engine]   REFUSED {result.reason}: {result.message}", RED))
        for monster in step.monsters:
            print(paint(f"  [{monster.actor}]   {monster.result.message}", YELLOW))
    if outcome.narration_source == "fallback":
        print(paint("  [agent]    no usable narration; showing the engine's own words", YELLOW))


def _intent(raw: str) -> str:
    try:
        intent = json.loads(raw).get("intent")
    except (json.JSONDecodeError, AttributeError):
        return ""
    return f"   ({intent})" if intent else ""


def print_notices(outcome: TurnOutcome) -> None:
    for notice in outcome.notices:
        print(paint(f"  » {notice.text}", MAGENTA))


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

    try:
        agent = Agent(world, files, ZhipuClient(settings), max_tool_calls=settings.max_tool_calls)
    except WorldMismatchError as exc:
        sys.exit(f"{exc}\nThis save belongs to an older version of the world. Start over with: python cli.py --new")

    print(paint(f"Model: {settings.model}   Session: {args.session}   Transcript: {transcript_path(files)}", DIM))
    print()
    print(agent.opening_scene())

    if agent.ended:
        print()
        print(paint("This adventure has already ended.", BOLD))
        print(agent.stored_epilogue() or "")
        print(paint("\nStart a new one with: python cli.py --new", DIM))
        return

    while True:
        mode = agent.state.mode.value
        try:
            player_input = input(paint(f"\n[{mode}] > ", BOLD)).strip()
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
        print_notices(outcome)
        print()
        print(outcome.narration)

        if agent.ended:
            ending = agent.epilogue()
            print()
            print(paint("── Epilogue ──", BOLD))
            print(ending.narration)
            break
    print(paint(f"\nProgress saved. Transcript: {transcript_path(files)}", DIM))


if __name__ == "__main__":
    main()
