"""Layer 1c: the goblin follows its 'chase' script, through the same rules as the player."""

from gm.tool_engine.behaviors import chase
from tests.conftest import CAVE_SIDE_OF_GATE, NEXT_TO_GOBLIN, NEXT_TO_MERCHANT, make_game, move_to

WAIT = {"action": "interact", "argument": {"target": "merchant"}}  # a harmless legal action


def test_goblin_waits_while_player_is_in_village(world, state):
    move_to(state, "player", NEXT_TO_MERCHANT)
    step = make_game(world, state).act(WAIT)
    assert step.monsters == []
    assert step.state_after.entities["goblin"].pos == (8, 2)


def test_goblin_moves_at_most_two_tiles_towards_player_in_cave(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", (6, 1))
    move_to(state, "goblin", (9, 3))
    step = make_game(world, state).act({"action": "move", "argument": {"direction": "north"}})  # blocked: wall
    assert step.player.result.ok is False  # illegal, so the goblin must not move
    step = make_game(world, step.state_after).act({"action": "move", "argument": {"direction": "south", "steps": 1}})
    goblin_call = step.monsters[0]
    assert goblin_call.proposal == {"action": "move", "argument": {"to": "player"}}
    assert goblin_call.result.data["steps"] == 2
    assert goblin_call.result.data["arrived"] is False


def test_goblin_attacks_when_adjacent(world, state):
    move_to(state, "player", NEXT_TO_GOBLIN)
    # Player misses (1), goblin hits (20).
    step = make_game(world, state, rolls=[1, 20]).act({"action": "attack", "argument": {"target": "goblin"}})
    goblin_call = step.monsters[0]
    assert goblin_call.proposal["action"] == "attack"
    assert goblin_call.result.data["hit"] is True
    assert step.state_after.player.hp == 9


def test_goblin_ignores_player_in_the_doorway(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", (5, 2))  # standing in the open doorway, outside both zones
    move_to(state, "goblin", (9, 1))
    assert chase(world, state, "goblin") is None


def test_goblin_path_never_leaves_the_cave(world, state):
    # Player just inside the cave; the goblin's only short route would cut through
    # the doorway, so the engine must route it around inside the cave instead.
    state.entities["gate"].open = True
    move_to(state, "player", (6, 3))
    move_to(state, "goblin", (9, 3))
    step = make_game(world, state).act({"action": "move", "argument": {"direction": "north", "steps": 1}})
    for tile in step.monsters[0].result.data["path"]:
        assert tile[0] >= 6, "goblin stepped outside the cave"


def test_goblin_does_nothing_when_defeated(world, state):
    state.entities["goblin"].hp = 0
    move_to(state, "player", CAVE_SIDE_OF_GATE)
    state.entities["gate"].open = True
    step = make_game(world, state).act({"action": "move", "argument": {"direction": "south", "steps": 1}})
    assert step.monsters == []


def test_goblin_can_defeat_the_player(world, state):
    state.player.hp = 1
    move_to(state, "player", NEXT_TO_GOBLIN)
    step = make_game(world, state, rolls=[1, 20]).act({"action": "attack", "argument": {"target": "goblin"}})
    assert step.state_after.player.hp == 0
    after = make_game(world, step.state_after).act(WAIT)
    assert after.player.result.reason == "actor_defeated"
