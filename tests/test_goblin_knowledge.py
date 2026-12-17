"""What the goblin game's player knows (v4 to v5.2 playtests): the scene, landmarks and the state card, prices
learned by asking, rumours that become knowledge, and the written intro.
"""


from gm.models import Mode
from gm.tool_engine.engine import observe
from gm.tool_engine.prompts import build_planner_prompt
from gm.tool_engine.views import narrator_scene
from tests.conftest import (
    NEXT_TO_GOBLIN,
    VILLAGE_SIDE_OF_GATE,
    at_merchant,
    make_game,
    merchant_view,
    move_to,
)
from tests.test_agent import call, done, make_agent

# ---------------------------------------------------------------- the narrator's scene


def test_far_away_people_are_background_and_vanish_in_combat(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", (6, 2))
    scene = narrator_scene(world, observe(world, state), False)
    odo = next(e for e in scene["in_sight"] if e["name"] == "merchant")
    assert odo["background"] is True

    move_to(state, "player", NEXT_TO_GOBLIN)
    state.mode = Mode.COMBAT
    scene = narrator_scene(world, observe(world, state), False)
    assert "merchant" not in [e["name"] for e in scene["in_sight"]]


def test_unchanged_landmarks_are_not_marked_new(world, state):
    first = observe(world, state)
    scene = narrator_scene(world, first, False, {e["name"]: e for e in first["nearby"]})
    assert not any(e.get("new") for e in scene["in_sight"])
    state.entities["gate"].open = True
    scene = narrator_scene(world, observe(world, state), False, {e["name"]: e for e in first["nearby"]})
    assert next(e for e in scene["in_sight"] if e["name"] == "gate")["new"] is True


def test_state_card_and_multiline_engine_record(world, state):
    from gm.core.live import format_record
    from gm.tool_engine.scene import state_card

    card = state_card(observe(world, state)).split("\n")
    assert len({len(line) for line in card}) == 1, "every line of the card has the same width"
    flat = " ".join(" ".join(line.strip("|+- ").split()) for line in card)
    assert "On the stall: a sword" in flat and "yours for" not in flat, "no price until told"
    text = format_record({"time": "2026-11-24T20:42:53.865+00:00", "turn": 18, "source": "engine",
                          "text": "LEGAL attack\nentities.goblin.hp: 5 → 2\nround: 2 → 3"}).split("\n")
    assert text[0].endswith("[18]  engine    LEGAL attack") and text[1].strip() == "entities.goblin.hp: 5 → 2"


def test_memory_past_its_cap_shows_only_the_new_entry():
    from gm.tool_engine.transcript import _appended

    assert _appended(["a", "b", "c"], ["b", "c", "d"]) == ["d"]
    assert _appended([1, 3], [2, 1]) is None, "a position is a change, not an append"


# ---------------------------------------------------------------- what the player knows


def test_asking_for_the_sword_reveals_the_price_and_takes_nothing(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [
        call("interact", target="merchant", dialogue="ask_for", about="sword"), done(),
        "*taps the blade* Not free, friend. Your gold for it.", "Odo shakes his head.",
    ], prepare=at_merchant)
    assert merchant_view(world, agent.state)["prices"] == {}

    outcome = agent.run_turn("get the sword")
    assert "sword_offer" in outcome.event.dialogue[0].facts_given
    assert agent.state.player.inventory == ["gold"], "asking is not buying"
    assert merchant_view(world, agent.state)["prices"] == {"sword": "gold"}, "now the player knows the price"
    npc = llm.messages_for("npc")[0][1]["content"]
    assert "The traveler asks you for the sword." in npc, "Odo sees what the player did, even without words"


def test_appearance_does_not_show_a_sword_that_may_be_sold(world):
    assert "sword" not in world.entities["merchant"].appearance


def test_new_game_opens_with_the_written_intro_and_goal(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [])
    opening = agent.opening_scene()
    assert opening.startswith(world.intro) and f"Goal: {world.goal}" in opening
    assert "price unknown" not in opening and "On the stall: a sword" in opening


# ---------------------------------------------------------------- I: heard of, not seen


def test_the_intro_makes_the_goblin_a_rumour_not_a_sighting(world, state):
    o = observe(world, state)
    assert o["heard_of"] == {"goblin": "cave"} and "goblin" not in [i["name"] for i in o["nearby"]]
    assert "goblin" not in state.player.known


def test_walking_to_a_rumour_heads_for_where_it_is_said_to_be(world, state):
    step = make_game(world, state).act({"action": "move", "argument": {"to": "goblin"}})
    assert step.player.result.reason == "gate_closed"
    assert "where the goblin is said to be" in step.player.result.message


def test_attacking_a_rumour_says_what_the_player_knows(world, state):
    step = make_game(world, state).act({"action": "attack", "argument": {"target": "goblin"}})
    assert step.player.result.reason == "unknown_target"
    assert "heard of the goblin but have not seen it" in step.player.result.message


def test_seeing_it_turns_the_rumour_into_knowledge(world, state):
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    step = make_game(world, state).act({"action": "interact", "argument": {"target": "gate"}})
    assert "goblin" in step.state_after.player.known and "goblin" not in step.state_after.player.heard_of


def test_an_npc_fact_can_tell_of_an_entity(world, state):
    from gm.tool_engine.witness import record_speech

    state.player.heard_of = {}
    record_speech(world, state, "merchant", "A goblin raids us from the cave.", ["goblin_raids"])
    assert state.player.heard_of == {"goblin": "cave"}


def test_planner_state_lists_rumours(world, state):
    from gm.tool_engine.views import planner_view

    view = planner_view(observe(world, state), 3)
    assert view["heard_of"] == {"goblin": "not seen; said to be in the cave"}
    assert "STATE.heard_of" in build_planner_prompt(world, 3)
