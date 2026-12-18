"""NPC facts follow the state; notices report what the engine did in plain words."""

import pytest
from pydantic import ValidationError

from gm.models import World
from gm.tool_engine.tools.attack import AttackTool
from gm.tool_engine.tools.interact import npc_briefing
from tests.conftest import NEXT_TO_GOBLIN, NEXT_TO_MERCHANT, make_game, move_to


def test_first_meeting_shares_only_greeting_facts(world, state):
    briefing = npc_briefing(world, state, "merchant", None)
    assert briefing["first_meeting"] is True
    assert briefing["fact_ids"] == ["intro", "sword_teaser"]
    assert not any("goblin" in f for f in briefing["facts_to_share"]), "no dumping on first meeting"


def test_merchant_sword_facts_change_after_the_trade(world, state):
    before = npc_briefing(world, state, "merchant", "ask_for", "sword")
    assert before["offers"] == {"sword": "gold"}
    assert before["fact_ids"][-1] == "sword_offer"

    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    after = npc_briefing(world, game.state, "merchant", "ask_about", "the blade")
    assert after["offers"] == {}
    assert "sword_offer" not in after["fact_ids"], "no stale sales pitch"
    assert any("draw it before any fight" in f for f in after["facts_to_share"])


def test_merchant_celebrates_once_the_goblin_is_dead(world, state):
    state.entities["goblin"].hp = 0
    facts = npc_briefing(world, state, "merchant", "ask_about", "goblin")["facts_to_share"]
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
        {"id": "x", "acts": ["chat"], "text": "x", "when": {"player_has_item": "potion"}})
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
    from gm.tool_engine.engine import observe

    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    game.act({"action": "interact", "argument": {"target": "merchant", "say": "hello"}})
    assert game.state.talking_to == "merchant"
    assert observe(world, game.state)["talking_to"] == "merchant"
    game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    assert game.state.talking_to == "merchant", "trading with him keeps the conversation going"
    game.act({"action": "move", "argument": {"to": "gate"}})
    assert game.state.talking_to is None


def test_a_fact_can_only_reveal_the_price_of_something_sold(world_data):
    world_data["entities"]["merchant"]["facts"][0]["reveals_price"] = "gold"
    with pytest.raises(ValidationError, match="does not sell"):
        World.model_validate(world_data)


def test_unknown_dialogue_act_is_rejected(world_data):
    world_data["entities"]["merchant"]["facts"][0]["acts"] = ["flirt"]
    with pytest.raises(ValidationError, match="acts"):
        World.model_validate(world_data)


def test_facts_need_the_right_act_and_subject(world, state):
    state.entities["merchant"].memory = []
    def ids(act, about=None):
        state.entities["merchant"].told = ["intro", "sword_teaser"]
        return npc_briefing(world, state, "merchant", act, about)["fact_ids"]

    assert ids("ask_about", "the goblin raids") == ["goblin_raids"]
    assert ids("ask_about", "the weather") == [], "no matching subject: nothing new to tell"
    assert ids("ask_for", "sword") == ["sword_offer"]
    assert ids("chat") == ["village_fear"]
    assert ids("ask_for_help") == ["help_arm"], "advice follows the player's progress"


def test_guidance_moves_on_with_progress(world, state):
    def advice():
        return npc_briefing(world, state, "merchant", "ask_for_help")["fact_ids"]

    assert "help_arm" in advice()
    state.player.inventory = ["sword"]
    assert "help_gate" in advice()
    state.entities["gate"].open = True
    assert "help_fight" in advice()
    state.entities["goblin"].hp = 0
    assert "goblin_dead" in advice() and not any(i.startswith("help_") for i in advice())


def test_planner_sees_a_price_only_after_being_told(world, state):
    from gm.tool_engine.engine import observe

    def merchant():
        return next(i for i in observe(world, state)["nearby"] if i["name"] == "merchant")

    assert merchant()["on_display"] == ["sword"]
    assert merchant()["prices"] == {}, "the player has not been told the price"
    assert "topics" not in merchant()
    state.entities["merchant"].told = ["sword_offer"]
    assert merchant()["prices"] == {"sword": "gold"}


def test_npc_data_never_reaches_the_planner(world, tmp_path):
    from tests.test_agent import call, done, make_agent

    agent, llm = make_agent(world, tmp_path, [call("interact", target="merchant", say="any news?",
                                                   dialogue="ask_about", about="news"),
                                              done(), "*frowns* Dark times.", "Odo frowns."],
                            prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT))
    agent.run_turn('"any news?"')
    planner = llm.all_text("planner")
    for fact in world.entities["merchant"].facts:
        assert fact.text not in planner
