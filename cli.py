"""Play the game in the terminal, with the agent's decisions shown under each line of story.

    python cli.py              # resume session "demo", or start it if it does not exist
    python cli.py --new        # delete session "demo" and start over
    python cli.py --quiet      # hide the live system log (notices and story only)

Inside the game: type what you want to do in plain words.
    /state   show the current scene again      /quit   leave (progress is already saved)

While a turn runs, each model call, engine verdict and save is printed as it happens and
appended to saves/<session>/live.jsonl (follow it from another terminal with
python scripts/tail_live.py). When the turn ends it is written to saves/<session>/transcript.md:
what each model was given, its reasoning and replies, and how the engine responded.
"""

import argparse
import shutil
import sys

from gm.agent import Agent, TurnOutcome
from gm.config import Settings
from gm.live import ENGINE, ERROR, MONSTER, NOTICE, PLANNER, TURN, format_record
from gm.llm import ZhipuClient
from gm.scene import HOW_TO_PLAY, state_card
from gm.storage import SessionFiles, WorldMismatchError, load_world
from gm.transcript import transcript_path

USE_COLOR = sys.stdout.isatty()
DIM, CYAN, GREEN, RED, YELLOW, MAGENTA, BOLD = "2", "36", "32", "31", "33", "35", "1"
LIVE_COLORS = {TURN: BOLD, PLANNER: CYAN, "npc": CYAN, "narrator": CYAN, "epilogue": CYAN,
               MONSTER: YELLOW, ERROR: RED}


def paint(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def live_printer(record: dict) -> None:
    """Print one live-log record the moment the agent writes it (the system's view of the turn)."""
    source = record["source"]
    if source == NOTICE:
        return  # shown to the player as » lines after the turn; still in live.jsonl
    code = LIVE_COLORS.get(source, DIM)
    if source == ENGINE:
        code = GREEN if record.get("data", {}).get("ok") else RED
    first, *changes = format_record(record).split("\n")
    print(paint("  " + first, code), flush=True)
    for line in changes:  # one state change per line, under its verdict
        print(paint("  " + line, DIM), flush=True)


def print_notices(outcome: TurnOutcome) -> None:
    for notice in outcome.notices:
        print(paint(f"  » {notice.text}", MAGENTA))


def main() -> None:
    parser = argparse.ArgumentParser(description="Game Master Agent")
    parser.add_argument("--session", default="demo")
    parser.add_argument("--new", action="store_true", help="delete this session and start over")
    parser.add_argument("--quiet", action="store_true", help="hide the live system log (notices and story only)")
    args = parser.parse_args()

    settings = Settings.from_env()
    world = load_world()
    files = SessionFiles(args.session)
    if args.new and files.folder.exists():
        shutil.rmtree(files.folder)

    try:
        listeners = [] if args.quiet else [live_printer]
        agent = Agent(world, files, ZhipuClient(settings), max_tool_calls=settings.max_tool_calls,
                      listeners=listeners)
    except WorldMismatchError as exc:
        sys.exit(f"{exc}\nThis save belongs to an older version of the world. Start over with: python cli.py --new")

    print(paint(f"Model: {settings.model}   Session: {args.session}   Transcript: {transcript_path(files)}", DIM))
    print()
    print(paint("── Intro ──", BOLD))
    print(agent.opening_scene())
    print()
    print(paint(HOW_TO_PLAY, DIM))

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
            print(state_card(agent.game.observe()))
            continue

        outcome = agent.run_turn(player_input)
        print_notices(outcome)
        print()
        if outcome.narration_source == "clarify":
            print(paint(f"(Game master) {outcome.narration}", YELLOW))
        else:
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
