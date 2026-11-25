"""NPC facts follow the state; notices report what the engine did in plain words."""

import pytest
from pydantic import ValidationError

from gm.models import World
from gm.tools.attack import AttackTool
from gm.tools.interact import npc_briefing
from tests.conftest import NEXT_TO_GOBLIN, NEXT_TO_MERCHANT, make_game, move_to


def test_first_meeting_shares_only_greeting_facts(world, state):
    briefing = npc_briefing(world, state, "merchant", None)
    assert briefing["first_meeting"] is True
    assert briefing["fact_ids"] == ["intro", "sword_teaser"]
    assert not any("goblin" in f for f in briefing["facts_to_share"]), "no dumping on first meeting"


def test_merchant_sword_facts_change_after_the_trade(world, state):
    before = npc_briefing(world, state, "merchant", "sword")
    assert before["offers"] == {"sword": "gold"}
    assert any("trade his sword" in f for f in before["facts_to_share"])

    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    after = npc_briefing(world, game.state, "merchant", "sword")
    assert after["offers"] == {}
    assert not any("trade his sword" in f for f in after["facts_to_share"]), "no stale sales pitch"
    assert any("draw it before any fight" in f for f in after["facts_to_share"])


def test_merchant_celebrates_once_the_goblin_is_dead(world, state):
    state.entities["goblin"].hp = 0
    facts = npc_briefing(world, state, "merchant", "trouble")["facts_to_share"]
    assert any("hero" in f for f in facts)
    assert not any("raiding" in f for f in facts)


def test_odo_remembers_only_what_he_witnessed(world, state):
    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state, rolls=[20, 5, 5])  # your attack, then initiative as the fight begins
    game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    memory = [m.text for m in game.state.entities["merchant"].memory]
    assert memory == ["The traveler hands you the gold and receives the sword."]
    assert game.state.journal[-1].text == "You hand Odo the gold and receive the sword."

    # A fight in the cave happens out of Odo's sight.
    game.state.entities["gate"].open = True
    game.state.player.known.append("goblin")
    move_to(game.state, "player", NEXT_TO_GOBLIN)
    game.act({"action": "attack", "argument": {"target": "goblin"}})
    assert len(game.state.entities["merchant"].memory) == 1
    assert "You attack the goblin and hit." in [j.text for j in game.state.journal]


def test_world_rejects_a_fact_about_an_unknown_item(world_data):
    world_data["entities"]["merchant"]["facts"].append(
        {"id": "x", "topic": "x", "text": "x", "when": {"player_has_item": "potion"}})
    world_data["entities"]["merchant"]["topics"]["x"] = "x"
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
    assert [n.text for n in trade.notices] == [
        "Obtained: sword.",
        "Handed over: gold.",
        "Tip: the sword is in your pack, not your hand. Draw it before a fight.",
    ]
    assert trade.notices[-1].kind == "tip"
    drawn = game.act({"action": "use_item", "argument": {"item": "sword"}})
    assert not any(n.kind == "tip" for n in drawn.notices), "the tip appears once, when the weapon arrives"
    refused = game.act({"action": "attack", "argument": {"target": "merchant"}})
    assert refused.notices[0].text == "The merchant is not hostile, so you will not attack them."


def test_bare_handed_warning_when_a_weapon_is_sheathed(world, state):
    state.player.inventory = ["sword"]
    move_to(state, "player", NEXT_TO_GOBLIN)
    step = make_game(world, state, rolls=[1, 1]).act({"action": "attack", "argument": {"target": "goblin"}})
    texts = [n.text for n in step.notices]
    assert "You are fighting bare-handed; your sword is still sheathed." in texts


def test_combat_begins_before_anyone_strikes(world, state):
    state.entities["gate"].open = True
    state.player.inventory, state.player.equipped = ["sword"], "sword"
    move_to(state, "player", (5, 2))           # in the doorway, goblin waiting just inside
    move_to(state, "goblin", (7, 2))
    step = make_game(world, state, rolls=[4, 15]).act({"action": "move", "argument": {"direction": "east", "steps": 1}})
    texts = [n.text for n in step.notices]
    assert texts[0].startswith("Combat begins. Initiative: the goblin 15, you 4. The goblin acts first.")
    assert not any(t.startswith("The goblin attacks") for t in texts), "nobody strikes in the step contact is made"
    assert step.state_after.player.hp == step.state_before.player.hp


def test_conversation_focus_starts_with_talking_and_ends_when_walking_away(world, state):
    from gm.engine import observe

    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    game.act({"action": "interact", "argument": {"target": "merchant", "say": "hello"}})
    assert game.state.talking_to == "merchant"
    assert observe(world, game.state)["talking_to"] == "merchant"
    game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    assert game.state.talking_to == "merchant", "trading with him keeps the conversation going"
    game.act({"action": "move", "argument": {"to": "gate"}})
    assert game.state.talking_to is None


def test_every_topic_needs_a_description(world_data):
    del world_data["entities"]["merchant"]["topics"]["trouble"]
    with pytest.raises(ValidationError, match="need a description"):
        World.model_validate(world_data)


def test_topic_descriptions_reach_only_the_planner(world, tmp_path):
    from tests.test_agent import call, done, make_agent

    agent, llm = make_agent(world, tmp_path, [call("interact", target="merchant", say="any news?", topic="trouble"),
                                              done(), "*frowns* Dark times.", "Odo frowns."],
                            prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT))
    agent.run_turn('"any news?"')
    hint = world.entities["merchant"].topics["trouble"]
    assert hint in llm.all_text("planner")
    assert hint not in llm.all_text("npc") and hint not in llm.all_text("narrator")


def test_a_topic_disappears_once_told_and_returns_when_there_is_news(world, state):
    from gm.engine import observe

    def topics():
        return observe(world, state)["nearby"][0]["topics"]

    assert "trouble" in topics()
    state.entities["merchant"].told = ["goblin_raids"]
    assert "trouble" not in topics(), "everything on this topic has been said"
    state.entities["goblin"].hp = 0
    assert "trouble" in topics(), "the goblin's death is something new to tell"


def test_the_planner_is_told_topics_are_not_game_state(world):
    from gm.llm import build_planner_prompt

    assert "TOPICS ARE NOT STATE" in build_planner_prompt(world, 3)
