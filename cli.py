"""Play the game in the terminal, with the agent's decisions shown under each line of story.

    python cli.py              # resume session "demo", or start it if it does not exist
    python cli.py --new        # delete session "demo" and start over
    python cli.py --quiet      # hide the live system log (notices and story only)
    python cli.py --world blood_moon --show demo   # story | demo (one line per agent call) | debug (everything)
    python cli.py --world blood_moon --session inn   # the Blood Moon Inn (social deduction world)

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

from gm.core import terminal as term
from gm.core.config import Settings
from gm.core.live import ENGINE, ERROR, MONSTER, NOTICE, PLANNER, TURN, format_record
from gm.core.llm import ZhipuClient
from gm.core.storage import WORLDS, SessionFiles, WorldMismatchError
from gm.social.display import LEVELS, printer
from gm.social.loop import RoundOutcome, SocialLoop
from gm.social.screens import how_to_play, name_styles, player_card, resume_recap, round_title, scene_text
from gm.social.storage import load_social_world, open_social, read_social_events
from gm.tool_engine.agent import Agent, TurnOutcome
from gm.tool_engine.scene import HOW_TO_PLAY, state_card
from gm.tool_engine.storage import load_world
from gm.tool_engine.transcript import transcript_path

LIVE_ROLES = {TURN: "header", PLANNER: "agent", "npc": "agent", "narrator": "agent", "epilogue": "agent",
              MONSTER: "monster", ERROR: "error"}


def live_printer(record: dict) -> None:
    """Print one live-log record the moment the agent writes it (the system's view of the turn)."""
    source = record["source"]
    if source == NOTICE:
        return  # shown to the player as » lines after the turn; still in live.jsonl
    role = LIVE_ROLES.get(source, "log")
    if source == ENGINE:
        role = "ok" if record.get("data", {}).get("ok") else "error"
    first, *changes = format_record(record).split("\n")
    print(term.log("  " + first, role), flush=True)
    for line in changes:  # one state change per line, under its verdict
        print(term.log("  " + line), flush=True)


def print_notices(outcome: TurnOutcome) -> None:
    for item in outcome.notices:
        print(term.notice(item.text))


def main() -> None:
    parser = argparse.ArgumentParser(description="Game Master Agent")
    parser.add_argument("--session", default="demo")
    parser.add_argument("--new", action="store_true", help="delete this session and start over")
    parser.add_argument("--quiet", action="store_true", help="hide the live system log (notices and story only)")
    parser.add_argument("--world", default="goblin", choices=["goblin", "blood_moon"])
    parser.add_argument("--show", choices=LEVELS, default="demo", help=(
        "Blood Moon Inn: how much of the agents' work to show while a round runs (default demo)"))
    args = parser.parse_args()

    settings = Settings.from_env()
    if args.world != "goblin":
        play_social(args, settings)
        return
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

    print(term.log(f"Model: {settings.model}   Session: {args.session}   Transcript: {transcript_path(files)}"))
    print()
    print(term.header("Intro"))
    print(term.story(agent.opening_scene()))
    print()
    print(term.log(term.wrap(HOW_TO_PLAY)))

    if agent.ended:
        print()
        print(term.header("This adventure has already ended"))
        print(term.story(agent.stored_epilogue() or ""))
        print(term.log("\nStart a new one with: python cli.py --new"))
        return

    while True:
        mode = agent.state.mode.value
        try:
            player_input = input(term.paint(f"\n[{mode}] > ", "header")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not player_input:
            continue
        is_command, command = term.slash_command(player_input)
        if is_command:
            if command == "quit":
                break
            if command in ("state", "look"):
                print(state_card(agent.game.observe()))
            elif command == "help":
                print(term.wrap(HOW_TO_PLAY))
            else:
                print(term.gm(term.UNKNOWN_COMMAND))
            continue

        outcome = agent.run_turn(player_input)
        print_notices(outcome)
        print()
        if outcome.narration_source == "clarify":
            print(term.gm(outcome.narration))
        else:
            print(term.story(outcome.narration))

        if agent.ended:
            ending = agent.epilogue()
            print()
            print(term.header("Epilogue"))
            print(term.story(ending.narration))
            break
    print(term.log(f"\nProgress saved. Transcript: {transcript_path(files)}"))


def print_round(world, outcome: RoundOutcome, show: str) -> None:
    """One round for the player, after the agents' lines: a header with the moon, then the passage in order,
    prose and dialogue as they happened (D44), names in bold. Mechanical notices (rolls, refusals) are shown
    at the demo and debug levels; the ending is named only on its screen. Clarify and decline are the game
    master talking, not story, and pass no time, so they get no round header."""
    print()
    if outcome.source in ("clarify", "decline"):
        print(term.gm(outcome.narration))
        return
    print(term.header(round_title(world, outcome.event.round)))
    previous = None
    for kind, value in outcome.passage:
        if kind == "prose":
            if previous == "line":
                print()
            print(term.story(value))
        else:
            if previous == "prose":
                print()
            print(term.speech(*value))
        previous = kind
    if outcome.notices and show != "story":
        print()
        for item in outcome.notices:
            print(term.notice(item["text"]))


def play_social(args: argparse.Namespace, settings: Settings) -> None:
    """The Blood Moon Inn: one message is one round; NPCs act on their own."""
    world = load_social_world(WORLDS[args.world])
    term.set_names(name_styles(world))  # D48: every name spelled and colored the same, model prose included
    files = SessionFiles(args.session)
    if args.new and files.folder.exists():
        shutil.rmtree(files.folder)
    try:
        state, resumed = open_social(files, world)
    except WorldMismatchError as exc:
        sys.exit(f"{exc}\nStart over with: python cli.py --world {args.world} --session {args.session} --new")
    loop = SocialLoop(world, state, ZhipuClient(settings), files=files,
                      listeners=[printer("story" if args.quiet else args.show, world)])
    print(term.log(f"Model: {settings.model}   Session: {args.session}   Log: {files.folder}"))
    print()
    print(term.header(world.title))
    if resumed:
        events = read_social_events(files.events_path)
        print(term.story(resume_recap(world, state, events[-1].narration if events else None)))
    else:
        print(term.story(world.intro))
    print()
    print(term.story(scene_text(world, state, world.player_id)))
    if not resumed:
        print(term.paint(term.wrap(f"Goal: {world.goal}"), "header"))
    print(term.log(term.wrap("Type what you do or say. /look the room, /state you and your basket, /help how to "
                             "play, /quit leave.")))
    while not loop.ended:
        try:
            text = input(term.paint(f"\n[round {loop.state.round + 1}/{world.rules.max_turns}] > ", "header"))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        is_command, command = term.slash_command(text)
        if is_command:
            if command == "quit":
                break
            if command == "state":
                print(term.story(player_card(world, loop.state, loop.state.round + 1)))
            elif command == "look":
                print(term.story(scene_text(world, loop.state, world.player_id)))
            elif command == "help":
                print(term.wrap(how_to_play(world)))
            else:
                print(term.gm(term.UNKNOWN_COMMAND))
            continue
        print_round(world, loop.run_round(text), "story" if args.quiet else args.show)
    if loop.ended:
        ending = world.endings[loop.state.ending]
        print()
        print(term.header(f"{ending.title} ({ending.type.value})"))  # the one place the ending is named (D52)
        print(term.story(ending.epilogue))
    print(term.log(f"\nProgress saved in {files.folder}"))


if __name__ == "__main__":
    main()
