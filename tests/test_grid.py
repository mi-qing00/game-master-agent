"""Layer 1a: paths and ranges, including a randomized check of map invariants."""

import random

from gm.core.dice import Dice
from gm.core.grid import Grid
from gm.models import GateState, MonsterDef, MonsterState
from gm.tool_engine.engine import Game
from tests.conftest import START, make_game, move_to


def test_shortest_path_to_merchant_is_three_steps(world, state):
    grid = Grid(world)
    goals = grid.approach_tiles(state, "player", state.entities["merchant"].pos)
    path = grid.shortest_path(state, "player", goals)
    assert path is not None and len(path) == 3


def test_closed_gate_blocks_and_open_gate_does_not(world, state):
    grid = Grid(world)
    cave = set(grid.zone_tiles("cave"))
    assert grid.shortest_path(state, "player", cave) is None
    state.entities["gate"].open = True
    assert grid.shortest_path(state, "player", cave) is not None


def test_move_stops_after_speed(world, state):
    state.entities["gate"].open = True
    step = make_game(world, state).act({"action": "move", "argument": {"to": "goblin"}})
    data = step.player.result.data
    assert step.player.result.ok
    assert data["steps"] == world.player_start.speed == 4
    assert data["arrived"] is False


def test_direction_move_is_capped_by_speed_and_walls(world, state):
    # From (1, 3) heading east: speed 4 allows 4 tiles, but the wall at x=5 stops it after 3.
    step = make_game(world, state).act({"action": "move", "argument": {"direction": "east", "steps": 9}})
    assert step.player.result.data["end"] == [4, 3]
    assert step.player.result.data["arrived"] is False


def test_direction_move_stops_at_other_actors(world, state):
    move_to(state, "player", (1, 1))  # merchant stands at (3, 1)
    step = make_game(world, state).act({"action": "move", "argument": {"direction": "east"}})
    assert step.player.result.data["end"] == [2, 1]


def test_already_adjacent_move_is_a_legal_no_op(world, state):
    move_to(state, "player", (3, 2))
    step = make_game(world, state).act({"action": "move", "argument": {"to": "merchant"}})
    assert step.player.result.ok and step.player.result.data["steps"] == 0


def test_random_play_never_breaks_map_invariants(world, state):
    """Fuzz: 400 random proposals. After every step, every actor stands on a
    free floor tile, HP stays in bounds, and the goblin never leaves the cave."""
    rng = random.Random(7)
    targets = ["merchant", "gate", "goblin", "village", "cave", "player", "nowhere"]
    proposals = (
        [{"action": "move", "argument": {"to": t}} for t in targets]
        + [{"action": "move", "argument": {"direction": d, "steps": 2}} for d in ("north", "south", "east", "west")]
        + [{"action": "interact", "argument": {"target": t}} for t in targets]
        + [{"action": "attack", "argument": {"target": t}} for t in targets]
        + [{"action": "use_item", "argument": {"item": i, "target": t}} for i in ("gold", "sword") for t in ("merchant", "goblin")]
        + [{"action": "use_item", "argument": {"item": "sword"}}]
    )
    grid = Grid(world)
    game = Game(world, state, Dice(random.Random(11)))
    goblin_def = world.entities["goblin"]
    assert isinstance(goblin_def, MonsterDef)

    for _ in range(400):
        game.act(rng.choice(proposals))
        s = game.state
        positions = [s.player.pos] + [
            e.pos for e in s.entities.values()
            if not isinstance(e, GateState) and not (isinstance(e, MonsterState) and e.hp <= 0)
        ]
        assert len(positions) == len(set(positions)), "two actors share a tile"
        assert all(grid.is_floor(p) for p in positions), "an actor is inside a wall"
        assert 0 <= s.player.hp <= s.player.max_hp
        goblin = s.entities["goblin"]
        assert 0 <= goblin.hp <= goblin_def.max_hp
        assert grid.zone_of(goblin.pos) == "cave"
        if not s.entities["gate"].open:
            assert s.player.pos != s.entities["gate"].pos

        if s.player.hp <= 0:  # restart so the fuzz keeps exercising rules
            game.state.player.hp = s.player.max_hp
            move_to(game.state, "player", START)
