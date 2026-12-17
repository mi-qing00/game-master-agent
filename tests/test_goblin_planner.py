"""The goblin game's planner (v4 to v5.2 playtests): conversation memory, clarify, reasoning fields, the plan
held in code, the one fix the engine suggests, and what the planner may and may not see.
"""

from gm.tool_engine.evals import CASES, _asks, _no_spending, judge
from gm.tool_engine.plan import PlanTracker, describe, matches, parse_entries
from gm.tool_engine.prompts import build_planner_prompt
from tests.conftest import NEXT_TO_MERCHANT, at_merchant, merchant_view, move_to
from tests.test_agent import REASONING, call, done, make_agent, planned

# ---------------------------------------------------------------- the planner remembers the conversation


def test_recent_messages_and_last_narration_reach_the_planner(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [done(), "Odo could tell you more.", done(), "Ok."], prepare=at_merchant)
    agent.run_turn("what do i do next?")
    agent.run_turn("ask Odo")
    second = llm.messages_for("planner")[1][1]["content"]
    assert second.startswith("TURN 2\nPLAYER: ask Odo")
    assert '[turn 1] "what do i do next?" -> command: scripted -> no action; the narrator answered' in second
    assert "WHAT THE PLAYER LAST READ" in second and "Odo could tell you more." in second


def test_recent_messages_survive_a_restart(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [done(), "Quiet."], prepare=at_merchant)
    agent.run_turn("look around")
    from gm.core.storage import SessionFiles
    from gm.tool_engine.agent import Agent
    from tests.test_agent import FakeLLM

    again = Agent(world, SessionFiles("test", saves_dir=tmp_path), FakeLLM([]), max_tool_calls=3)
    assert [m.said for m in again.state.recent] == ["look around"]


# ---------------------------------------------------------------- do exactly what was asked


def test_buying_two_makes_two_attempts_and_the_second_is_refused(world, tmp_path):
    first = {"addressed_to": "game master", "intent": "command: buy two swords",
             "plan": [{"action": "use_item", "item": "gold", "target": "merchant"}, {"action": "use_item", "item": "gold", "target": "merchant"}],
             "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}
    agent, llm = make_agent(world, tmp_path, [
        first, call("use_item", item="gold", target="merchant"), done(),
        "*raises an eyebrow* Two? I only ever had the one, friend.",
        "Odo hands you the blade.",
    ], prepare=at_merchant)
    outcome = agent.run_turn("i'll buy two")
    assert [s.player.result.ok for s in outcome.event.steps] == [True, False]
    assert outcome.event.steps[1].player.result.reason == "item_not_in_inventory"

    npc_input = llm.messages_for("npc")[0][1]["content"]
    assert "YOU ARE REACTING" in npc_input
    assert "The traveler tried to hand you their gold, but they had nothing of the kind left." in npc_input
    line = outcome.event.dialogue[0]
    assert (line.mode, line.gesture, line.line) == ("react", "raises an eyebrow", "Two? I only ever had the one, friend.")
    assert agent.state.journal[-1].text == 'Odo said: "Two? I only ever had the one, friend."'


# ---------------------------------------------------------------- clarification


def test_clarify_asks_back_and_the_answer_is_read_with_the_question(world, tmp_path):
    clarify = {"addressed_to": "game master", "intent": "unclear: Odo or game master", "plan": [], "action": "clarify",
               "argument": {"question": "Are you asking Odo, or asking me?"}}
    agent, llm = make_agent(world, tmp_path, [clarify, done(), "You could try the gate."], prepare=at_merchant)
    asked = agent.run_turn("what do i do next?")
    assert asked.narration == "Are you asking Odo, or asking me?" and asked.narration_source == "clarify"
    assert [c["role"] for c in asked.trace] == ["planner"], "no narrator call for a clarification"
    assert agent.state.pending_clarification.question == "Are you asking Odo, or asking me?"

    agent.run_turn("you")
    turn_two = llm.messages_for("planner")[1][1]["content"]
    assert 'This answers your question from turn 1, "Are you asking Odo, or asking me?"' in turn_two
    assert agent.state.pending_clarification is None


def test_clarify_after_an_action_is_treated_as_done(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"),
                                            {"action": "clarify", "argument": {"question": "Then what?"}}, "Ok."])
    outcome = agent.run_turn("go to the merchant")
    assert outcome.narration_source == "model" and agent.state.pending_clarification is None


# ---------------------------------------------------------------- the planner


def test_planner_reasoning_fields_are_recorded(world, tmp_path):
    first = {"addressed_to": "merchant", "refers_back_to": '"what do i do next?"',
             "intent": "speech: repeat the question to Odo", "plan": ["ask Odo what to do next"],
             **call("interact", target="merchant", say="what do i do next?", dialogue="ask_for_help")}
    agent, _ = make_agent(world, tmp_path, [first, done(), "Get a blade first.", "Odo points at his stall."],
                          prepare=at_merchant)
    lines = []
    agent.live.listeners.append(lambda record: lines.append(record.get("text", "")))
    agent.run_turn("ask Odo")
    assert any("refers back to" in line and "what do i do next" in line for line in lines)
    assert "help_arm" in agent.state.entities["merchant"].told, "advice follows progress: arm yourself"


def test_planner_is_not_asked_again_after_a_decline(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [call("decline", reason="impossible", request="become all-powerful"),
                                              "You cannot."])
    agent.run_turn("make me super powerful")
    assert len(llm.messages_for("planner")) == 1


def test_planner_prompt_teaches_reasoning_not_cases(world):
    prompt = build_planner_prompt(world, 3)
    assert "HOW TO REASON" in prompt and "addressed_to" in prompt and "refers_back_to" in prompt
    assert "TOPICS" not in prompt
    for case in CASES:
        if case.kind in ("literal", "context"):
            assert case.player_input.strip('"').lower() not in prompt.lower(), f"eval sentence in prompt: {case.name}"


def test_planner_state_has_no_npc_secrets(world, state):
    item = merchant_view(world, state)
    assert set(item) >= {"on_display", "prices"} and "offers" not in item and "topics" not in item


# ---------------------------------------------------------------- the eval checks arguments


def test_eval_judges_arguments_as_well_as_actions():
    case = next(c for c in CASES if c.name == "get the sword")
    ask = [{"action": "interact", "argument": {"target": "merchant", "dialogue": "ask_for", "about": "sword"}}]
    buy = [{"action": "use_item", "argument": {"item": "gold", "target": "merchant"}}]
    chat = [{"action": "interact", "argument": {"target": "merchant", "dialogue": "chat"}}]
    assert judge(case, "interact", ask)
    assert not judge(case, "use_item", buy)
    assert not judge(case, "interact", chat), "right tool, wrong dialogue act"
    assert _asks("ask_for_help", say_has="next")(
        [{"action": "interact", "argument": {"dialogue": "ask_for_help", "say": "What do I do next?"}}])
    assert not _no_spending(buy)


def test_held_out_cases_exist_for_every_new_rule():
    held = [c for c in CASES if c.held_out]
    assert len(held) >= 4 and {c.kind for c in held} >= {"literal", "context"}


# ---------------------------------------------------------------- v5.1: replies checked in code


def test_a_decline_without_request_is_completed_not_malformed(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [{"addressed_to": "game master", "intent": "impossible: superman",
                                             "plan": [], "action": "decline", "argument": {"reason": "impossible"}},
                                            "You are only yourself."])
    outcome = agent.run_turn("i am superman")
    result = outcome.event.steps[0].player.result
    assert result.reason == "declined" and result.data["request"] == "i am superman"


def test_a_first_reply_without_reasoning_is_sent_back_once(world, tmp_path):
    bare = {"action": "move", "argument": {"to": "merchant"}}
    agent, llm = make_agent(world, tmp_path, [bare, call("move", to="merchant"), done(), "You walk over."])
    agent.run_turn("walk to the merchant")
    assert "CHECK: The first reply of a turn must give" in llm.all_text("planner")
    assert len(agent.state.journal) == 1, "the action ran once, after the corrected reply"


def test_prompt_says_how_to_choose_between_the_four_replies(world):
    prompt = build_planner_prompt(world, 3)
    assert "CHOOSING YOUR REPLY" in prompt and "Never skip an entry because you expect a refusal" in prompt
    assert "Game state never makes something impossible" in prompt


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
