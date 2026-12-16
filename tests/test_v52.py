"""v5.2 from the sixth playtest: the planner is held to its plan in code, the engine suggests the
only fix it accepts, the player knows of things they have heard about, and NPCs reply as JSON."""

from gm.tool_engine.engine import observe
from gm.tool_engine.plan import PlanTracker, describe, matches, parse_entries
from gm.tool_engine.prompts import build_npc_prompt, build_planner_prompt, parse_npc_reply
from tests.conftest import NEXT_TO_MERCHANT, VILLAGE_SIDE_OF_GATE, make_game, move_to
from tests.test_agent import REASONING, call, done, make_agent, planned

# ---------------------------------------------------------------- G and H: the plan, held in code


def test_turn_9_no_steps_of_its_own_around_a_refusal(world, tmp_path):
    """Playtest 6, turn 9: "attack the goblin" before it was seen. The walk was refused at the closed gate,
    and the planner then walked to the gate and opened it, which nobody asked for."""
    first = {**REASONING, "plan": [{"action": "move", "target": "goblin"}, {"action": "attack", "target": "goblin"}],
             "action": "move", "argument": {"to": "goblin"}}
    agent, llm = make_agent(world, tmp_path, [
        first,
        call("move", to="gate"),           # its own idea: sent back unrun
        call("attack", target="goblin"),   # the next plan entry: run, and refused
        done(), "The gate is shut; the goblin is somewhere beyond it.",
    ])
    outcome = agent.run_turn("attack the goblin")
    calls = [(s.player.proposal["action"], s.player.result.reason) for s in outcome.event.steps]
    assert calls == [("move", "gate_closed"), ("attack", "unknown_target")]
    assert "CHECK: that call is not in your plan, so it was not run" in llm.all_text("planner")
    assert agent.state.entities["gate"].open is False, "nothing the player did not ask for happened"


def test_the_engine_suggests_the_one_fix_and_the_entry_is_tried_again(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [
        call("interact", target="merchant"),   # too far away: the engine suggests walking up
        call("move", to="merchant"),           # that fix
        call("interact", target="merchant"),   # the same entry again
        done(), "Odo waves.", "You greet Odo.",
    ])
    outcome = agent.run_turn("talk to the merchant")
    first = outcome.event.steps[0].player.result
    assert first.reason == "target_not_adjacent"
    assert first.data["fix"] == {"action": "move", "argument": {"to": "merchant"}}
    assert [s.player.result.ok for s in outcome.event.steps] == [False, True, True]


def test_only_one_fix_per_entry(world):
    tracker = PlanTracker([{"action": "attack", "target": "goblin"}])
    fix = {"action": "move", "argument": {"to": "goblin"}}
    tracker.record("entry", ok=False, fix=fix)
    assert tracker.accepts({"action": "move", "argument": {"to": "goblin"}}) == "fix"
    tracker.record("fix", ok=True, fix=None)
    assert tracker.accepts({"action": "attack", "argument": {"target": "goblin"}}) == "entry"
    tracker.record("entry", ok=False, fix=fix)
    assert tracker.remaining == [] and tracker.fix is None, "a second refusal ends the entry"


def test_done_with_entries_left_is_sent_back_once(world, tmp_path):
    two = [{"action": "use_item", "item": "gold", "target": "merchant"}] * 2
    first = {**REASONING, "plan": two, "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}
    agent, llm = make_agent(world, tmp_path, [
        first, done(), call("use_item", item="gold", target="merchant"), done(),
        "*shrugs*", "Odo hands you the blade.",
    ], prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT))
    outcome = agent.run_turn("buy two swords")
    assert "CHECK: plan entries not called yet" in llm.all_text("planner")
    assert [s.player.result.ok for s in outcome.event.steps] == [True, False], "the second purchase was tried"


def test_plan_entries_must_be_objects(world, tmp_path):
    loose = {**REASONING, "plan": ["walk to the merchant"], "action": "move", "argument": {"to": "merchant"}}
    agent, llm = make_agent(world, tmp_path, [loose, call("move", to="merchant"), done(), "You walk over."])
    agent.run_turn("walk to the merchant")
    assert '"plan" must list every action you will call as objects' in llm.all_text("planner")


def test_plan_entry_matching():
    assert parse_entries([{"action": "move", "target": "gate"}]) and parse_entries(["move"]) is None
    assert matches({"action": "move", "target": "Gate"}, {"action": "move", "argument": {"to": "gate"}})
    assert not matches({"action": "move", "target": "gate"}, {"action": "move", "argument": {"to": "cave"}})
    assert matches({"action": "use_item", "item": "gold", "target": "merchant"},
                   {"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    assert describe({"action": "use_item", "item": "gold", "target": "merchant"}) == "use_item gold on merchant"


def test_prompt_states_the_fix_rule_and_plan_format(world):
    prompt = build_planner_prompt(world, 3)
    assert "Never add a step of your own to get around a refusal" in prompt
    assert '"plan": [{"action": "<tool>", "target": "<name>"}' in prompt
    assert "one fix that serves" not in prompt


def test_several_calls_need_a_plan_that_lists_them(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [
        planned(call("move", to="gate"), call("interact", target="gate")), call("interact", target="gate"), done(),
        "The gate opens."])
    outcome = agent.run_turn("go to the gate and open it")
    assert [s.player.result.ok for s in outcome.event.steps] == [True, True]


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


# ---------------------------------------------------------------- J: NPC replies as JSON


def test_npc_json_keeps_gestures_out_of_speech():
    """Playtest 6, turn 7: a second gesture in the middle of the line was recorded as speech."""
    reply = '{"gesture": "wipes his brow", "say": "Next you march to the cave. I\'d come, but someone minds the shop."}'
    assert parse_npc_reply(reply) == ("wipes his brow", "Next you march to the cave. I'd come, but someone minds the shop.")
    assert parse_npc_reply('{"gesture": "nods", "say": null}') == ("nods", "")
    assert parse_npc_reply("*nods* Fine blade.") is None, "not JSON: the old parser takes over"
    assert '"gesture"' in build_npc_prompt("Odo", "a trader")


def test_an_old_style_npc_reply_still_works(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("interact", target="merchant", say="hi"), done(),
                                            "*waves* Hello there.", "Odo waves."],
                          prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT))
    outcome = agent.run_turn('say "hi"')
    line = outcome.event.dialogue[0]
    assert (line.gesture, line.line) == ("waves", "Hello there.")
