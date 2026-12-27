"""Play a world in the terminal.

    python cli.py                          # the Blood Moon Inn, session "demo" (resumed if it exists)
    python cli.py --session inn --new      # archive that session and start over
    python cli.py --show debug             # story | demo (one line per agent call) | debug (everything)
    python cli.py --quiet                  # the story only (same as --show story)

Inside the game: type what you do or say. /look the room, /state you, /help how to play, /quit leave.

While a round runs, each model call, engine verdict and save is appended to saves/<session>/live.jsonl (follow it
from another terminal with python scripts/tail_live.py); the finished round goes to saves/<session>/transcript.md.
"""

import argparse
import sys

from gm.agents.profiles import AgentSettings
from gm.agents.zhipu import ZhipuClient
from gm.core.storage import DEFAULT_WORLD, WORLDS, SessionFiles, WorldMismatchError
from gm.engine.session.loop import SocialLoop
from gm.engine.session.output import Prose, RoundView
from gm.engine.session.storage import load_social_world, open_social, read_social_events
from gm.frontends.cli import terminal as term
from gm.frontends.cli.display import LEVELS, printer
from gm.frontends.cli.screens import how_to_play, name_styles, player_card, resume_recap, round_title, scene_text


def main() -> None:
    parser = argparse.ArgumentParser(description="Game Master Agent")
    parser.add_argument("--session", default="demo")
    parser.add_argument("--new", action="store_true", help="archive this session's folder and start over")
    parser.add_argument("--quiet", action="store_true", help="the story only (same as --show story)")
    parser.add_argument("--world", default=DEFAULT_WORLD, choices=sorted(WORLDS))
    parser.add_argument("--show", choices=LEVELS, default="demo",
                        help="how much of the agents' work to show while a round runs (default demo)")
    args = parser.parse_args()
    play(args, AgentSettings.from_env())


def print_round(world, view: RoundView, show: str) -> None:
    """One round for the player, after the agents' lines: a header with the moon, then the passage in order,
    prose and dialogue as they happened (D44), names in bold. Mechanical notices (rolls, refusals) are shown
    at the demo and debug levels; the ending is named only on its screen. Clarify and decline are the game
    master talking, not story, and pass no time, so they get no round header."""
    print()
    if view.kind != "story":
        print(term.gm(" ".join(part.text for part in view.passage if isinstance(part, Prose))))
        return
    print(term.header(round_title(world, view.round)))
    previous = None
    for part in view.passage:
        if isinstance(part, Prose):
            if previous == "line":
                print()
            print(term.story(part.text))
        else:
            if previous == "prose":
                print()
            print(term.speech(part.speaker, part.words))
        previous = part.kind
    if view.notices and show != "story":
        print()
        for notice in view.notices:
            print(term.notice(notice.text))


def play(args: argparse.Namespace, settings: AgentSettings) -> None:
    """One message is one round; NPCs act on their own."""
    world = load_social_world(WORLDS[args.world])
    term.set_names(name_styles(world))  # D48: every name spelled and colored the same, model prose included
    files = SessionFiles(args.session)
    archived = files.archive() if args.new else None
    if archived:
        print(term.log(f"Earlier session kept in {archived}"))
    try:
        state, resumed = open_social(files, world)
    except WorldMismatchError as exc:
        sys.exit(f"{exc}\nStart over with: python cli.py --world {args.world} --session {args.session} --new")
    llm = ZhipuClient(settings)
    loop = SocialLoop(world, state, llm, files=files,
                      listeners=[printer("story" if args.quiet else args.show, world)])
    print(term.log(f"Model: {llm.model}   Session: {args.session}   Log: {files.folder}"))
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
        print_round(world, loop.run_round(text).view, "story" if args.quiet else args.show)
    if loop.ended:
        ending = world.endings[loop.state.ending]
        print()
        print(term.header(f"{ending.title} ({ending.type.value})"))  # the one place the ending is named (D52)
        print(term.story(ending.epilogue))
    print(term.log(f"\nProgress saved in {files.folder}"))
    if loop.usage.by_role_model:
        print(term.log("Model use this sitting:\n" + loop.usage.summary()))


if __name__ == "__main__":
    main()
