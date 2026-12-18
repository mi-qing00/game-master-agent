"""The goblin world's commands come from its world file (D1) and play exactly as v5."""

from gm.core.dice import Dice
from gm.tool_engine.engine import run_tool


def test_goblin_world_declares_its_commands(world):
    assert list(world.commands) == ["move", "attack", "use_item", "interact"]
    assert all(c.effects[0]["op"] == "v5_tool" for c in world.commands.values())


def test_unknown_action_lists_the_data_commands(world, state):
    _, result = run_tool(world, state, "player", {"action": "fly", "argument": {}}, Dice(scripted=[]))
    assert result.reason == "unknown_action"
    assert "move, attack, use_item, interact" in result.message


def test_a_command_missing_from_data_is_unknown(world, state):
    del world.commands["attack"]
    _, result = run_tool(world, state, "player", {"action": "attack", "argument": {"target": "goblin"}},
                         Dice(scripted=[]))
    assert result.reason == "unknown_action"
