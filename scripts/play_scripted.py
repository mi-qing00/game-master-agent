"""Week 1 check: play the whole game with hard-coded proposals, no LLM.

Run it twice to see save and resume:

    python scripts/play_scripted.py --reset   # part 1: village, trade, gate; then exits
    python scripts/play_scripted.py           # part 2: resumes from disk, fights the goblin

The second run starts from saves/scripted/state.json, so the opening scene
proves the game state came from the file, not from memory.
"""

import argparse
import datetime
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.core.dice import Dice  # noqa: E402
from gm.core.storage import SessionFiles, append_event  # noqa: E402
from gm.models import SCHEMA_VERSION, Event, Step  # noqa: E402
from gm.tool_engine.engine import Game  # noqa: E402
from gm.tool_engine.scene import describe_scene  # noqa: E402
from gm.tool_engine.storage import load_world, open_session  # noqa: E402

SESSION = "scripted"

PART_1 = [
    ("walk over to the merchant", {"action": "move", "argument": {"to": "merchant"}}),
    ("talk to him", {"action": "interact", "argument": {"target": "merchant"}}),
    ("buy the sword with my gold", {"action": "use_item", "argument": {"item": "gold", "target": "merchant"}}),
    ("equip the sword", {"action": "use_item", "argument": {"item": "sword"}}),
    ("go to the cave", {"action": "move", "argument": {"to": "cave"}}),  # illegal: gate closed
    ("walk to the gate", {"action": "move", "argument": {"to": "gate"}}),
    ("open it", {"action": "interact", "argument": {"target": "gate"}}),
]

PART_2 = [("enter the cave", {"action": "move", "argument": {"to": "cave"}})] + [
    ("attack the goblin", {"action": "attack", "argument": {"target": "goblin"}})
] * 8


def describe(step: Step) -> str:
    r = step.player.result
    badge = "LEGAL  " if r.ok else f"ILLEGAL [{r.reason}]"
    lines = [f"  {badge} {r.message}"]
    for call in step.monsters:
        lines.append(f"  goblin  {call.proposal['action']} -> {call.result.message}")
    return "\n".join(lines)


def play(game: Game, files: SessionFiles, script: list[tuple[str, dict]]) -> None:
    index = files.next_event_index()
    for player_input, proposal in script:
        if game.observe()["status"] != "playing":
            break
        observation = game.observe()
        step = game.act(proposal)
        files.save(game.state)
        append_event(
            Event(
                schema_version=SCHEMA_VERSION,
                session_id=files.session_id,
                index=index,
                timestamp=datetime.datetime.now(datetime.UTC).isoformat(),
                player_input=player_input,
                observation=observation,
                steps=[step],
            ),
            files.events_path,
        )
        index += 1
        print(f'> "{player_input}"   proposal: {proposal}')
        print(describe(step))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete the saved session and start over")
    parser.add_argument("--seed", type=int, default=4)
    args = parser.parse_args()

    world = load_world()
    files = SessionFiles(SESSION)
    if args.reset and files.folder.exists():
        shutil.rmtree(files.folder)

    state, resumed = open_session(files, world)
    game = Game(world, state, Dice(random.Random(args.seed + state.turn)))
    print(describe_scene(game.observe(), resumed=resumed))
    print()

    play(game, files, PART_2 if resumed else PART_1)

    print()
    print(describe_scene(game.observe()))
    if not resumed:
        print(f"\nSaved to {files.state_path.relative_to(ROOT)}. Run the script again (without --reset) to resume.")
    else:
        print(f"\nEvent log: {files.events_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
