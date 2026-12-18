import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.core.dice import Dice  # noqa: E402
from gm.core.storage import DEFAULT_WORLD  # noqa: E402
from gm.models import GameState, World  # noqa: E402
from gm.tool_engine.engine import Game, observe  # noqa: E402
from gm.tool_engine.storage import load_world, new_state  # noqa: E402


@pytest.fixture
def world() -> World:
    return load_world(DEFAULT_WORLD)


@pytest.fixture
def world_data() -> dict:
    return json.loads(DEFAULT_WORLD.read_text())


@pytest.fixture
def state(world: World) -> GameState:
    return new_state(world, "test")


def make_game(world: World, state: GameState, rolls: list[int] | None = None) -> Game:
    """A game whose dice return exactly `rolls`, so outcomes are predictable."""
    return Game(world, state, Dice(scripted=rolls or []))


def move_to(state: GameState, name: str, pos: tuple[int, int]) -> None:
    if name == "player":
        state.player.pos = pos
    else:
        state.entities[name].pos = pos


# Positions in the shipped map (x, y). The gate sits in the doorway at (5, 2).
START = (1, 3)
NEXT_TO_MERCHANT = (3, 2)      # merchant is at (3, 1)
VILLAGE_SIDE_OF_GATE = (4, 2)
CAVE_SIDE_OF_GATE = (6, 2)
GOBLIN = (8, 2)
NEXT_TO_GOBLIN = (7, 2)


BOOKKEEPING = {"turn", "recent", "pending_clarification"}


def world_part(state: GameState) -> dict:
    """The state minus the agent's per-message bookkeeping: what a refusal or a question must not change."""
    return state.model_dump(exclude=BOOKKEEPING)


def at_merchant(s):
    move_to(s, "player", NEXT_TO_MERCHANT)


def merchant_view(world, state):
    return next(i for i in observe(world, state)["nearby"] if i["name"] == "merchant")
