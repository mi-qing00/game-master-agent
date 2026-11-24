"""NPC facts follow the state; notices report what the engine did in plain words."""

import pytest
from pydantic import ValidationError

from gm.models import World
from gm.tools.attack import AttackTool
from gm.tools.interact import npc_briefing
from tests.conftest import NEXT_TO_GOBLIN, NEXT_TO_MERCHANT, make_game, move_to


def test_merchant_facts_change_after_the_trade(world, state):
    before = npc_briefing(world, state, "merchant")
    assert before["offers"] == {"sword": "gold"}
    assert any("trade his sword" in f for f in before["facts"])

    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    after = npc_briefing(world, game.state, "merchant")
    assert after["offers"] == {}
    assert not any("trade his sword" in f for f in after["facts"]), "no stale sales pitch"
    assert any("already sold" in f for f in after["facts"])


def test_merchant_celebrates_once_the_goblin_is_dead(world, state):
    state.entities["goblin"].hp = 0
    facts = npc_briefing(world, state, "merchant")["facts"]
    assert any("hero" in f for f in facts)
    assert not any("raiding" in f for f in facts)


def test_world_rejects_a_fact_about_an_unknown_item(world_data):
    world_data["entities"]["merchant"]["facts"].append({"text": "x", "when": {"player_has_item": "potion"}})
    with pytest.raises(ValidationError, match="unknown item"):
        World.model_validate(world_data)


@pytest.mark.parametrize(
    "roll, hit, expected",
    [(20, True, "a perfect strike"), (15, True, "a solid hit"), (9, True, "a glancing hit"),
     (6, False, "a near miss"), (3, False, "a clean miss"), (1, False, "a clumsy fumble")],
)
def test_roll_quality_words(roll, hit, expected):
    assert AttackTool.describe_roll(roll, needed=8, die=20, hit=hit) == expected


def test_combat_notices_hide_monster_health(world, state):
    state.player.inventory, state.player.equipped = ["sword"], "sword"
    move_to(state, "player", NEXT_TO_GOBLIN)
    step = make_game(world, state, rolls=[15, 12]).act({"action": "attack", "argument": {"target": "goblin"}})
    texts = [n.text for n in step.notices]
    assert texts[0] == "You attack the goblin: roll 15 vs 8, a solid hit, 3 damage."
    assert "The goblin looks badly wounded." in texts
    assert "Your health: 9/10 (Healthy)." in texts
    assert "target_hp" not in step.player.result.data
    assert step.player.result.data["target_condition"] == "badly wounded"


def test_trade_and_refusal_notices(world, state):
    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    trade = game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    assert [n.text for n in trade.notices] == ["Obtained: sword.", "Handed over: gold."]
    refused = game.act({"action": "attack", "argument": {"target": "merchant"}})
    assert refused.notices[0].text == "The merchant is not hostile, so you will not attack them."
