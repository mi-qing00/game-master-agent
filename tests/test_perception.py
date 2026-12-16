"""The model only learns what the player's character has seen."""

import json

from gm.core.storage import save_state
from gm.tool_engine.engine import observe
from gm.tool_engine.scene import describe_scene
from gm.tool_engine.storage import load_state
from tests.conftest import VILLAGE_SIDE_OF_GATE, make_game, move_to


def names(observation):
    return [item["name"] for item in observation["nearby"]]


def test_goblin_is_hidden_behind_the_closed_gate(world, state):
    observation = observe(world, state)
    assert names(observation) == ["merchant", "gate"], "not seen, so not among the things around you"
    assert observation["heard_of"] == {"goblin": "cave"}, "the intro tells of it: a rumour, not a sighting"
    assert "goblin" not in json.dumps(observation["nearby"])
    assert "the goblin: not seen yet; said to be in the cave." in describe_scene(observation, resumed=False)
    assert any("scratching" in line for line in observation["atmosphere"]), "a hint may foreshadow it"


def test_opening_the_gate_reveals_the_goblin_and_says_so(world, state):
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    step = make_game(world, state).act({"action": "interact", "argument": {"target": "gate"}})
    assert "goblin" in step.state_after.player.known
    assert "You spot the goblin." in [n.text for n in step.notices]
    goblin = next(i for i in observe(world, step.state_after)["nearby"] if i["name"] == "goblin")
    assert goblin["condition"] == "unhurt"
    assert "hp" not in goblin, "monster health numbers stay hidden"


def test_knowledge_survives_a_restart_and_out_of_sight_things_are_remembered(world, state, tmp_path):
    state.entities["gate"].open = True
    game = make_game(world, state)
    assert "goblin" in game.state.player.known
    game.state.entities["gate"].open = False  # imagine the gate swung shut again
    path = tmp_path / "state.json"
    save_state(game.state, path)
    loaded = load_state(path, world)
    goblin = next(i for i in observe(world, loaded)["nearby"] if i["name"] == "goblin")
    assert goblin["visible"] is False
    assert "condition" not in goblin, "no live details about things out of sight"


def test_atmosphere_follows_the_state(world, state):
    state.entities["gate"].open = True
    lines = observe(world, state)["atmosphere"]
    assert any("open gate" in line for line in lines)
    assert not any("scratching" in line for line in lines)
