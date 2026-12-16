"""v4 behaviour from the third playtest: conversation memory, exact plans, clarification,
NPC reactions and the dialogue guard."""

from gm.models import Mode
from gm.tool_engine.agent import split_gesture, strip_quotes
from gm.tool_engine.checks import check_event, invented_quotes
from gm.tool_engine.engine import observe
from gm.tool_engine.views import narrator_scene
from tests.conftest import NEXT_TO_GOBLIN, NEXT_TO_MERCHANT, move_to
from tests.test_agent import call, done, make_agent


def at_merchant(s):
    move_to(s, "player", NEXT_TO_MERCHANT)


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


def test_a_gesture_alone_is_not_recorded_as_speech(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("use_item", item="gold", target="merchant"), done(),
                                            "*pockets the coins with a nod*", "Done."], prepare=at_merchant)
    outcome = agent.run_turn("buy the blade")
    assert outcome.event.dialogue[0].line == "" and outcome.event.dialogue[0].gesture == "pockets the coins with a nod"
    assert not any(e.text.startswith("Odo said") for e in agent.state.journal)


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


# ---------------------------------------------------------------- the dialogue guard


def test_invented_quotes_are_found_and_real_ones_pass():
    said = ["what do i need the sword for?", "Goblins, friend, goblins! Sharp enough for the job."]
    text = ('You ask, "what do I need the sword for?" Odo grins. "Goblins, friend, goblins!" '
            'Then he adds, "Mind how you swing that, goblins bite back."')
    assert invented_quotes(text, said) == ["Mind how you swing that, goblins bite back."]
    assert invented_quotes('He calls you "friend".', said) == [], "short quotes are ignored"


def test_narration_with_invented_dialogue_is_rewritten_once(world, tmp_path):
    bad = 'You draw the blade. Odo steps back. "Steady on, it is bought and paid for!"'
    agent, llm = make_agent(world, tmp_path, [call("use_item", item="sword"), done(), bad,
                                              "You draw the blade. Odo steps back, hands raised."],
                            prepare=lambda s: (at_merchant(s), setattr(s.player, "inventory", ["sword"])))
    outcome = agent.run_turn("draw the sword")
    assert outcome.narration == "You draw the blade. Odo steps back, hands raised."
    assert outcome.trace[-2]["invented_quotes"] == ["Steady on, it is bought and paid for!"]
    assert "CHECK FAILED" in llm.messages_for("narrator")[1][-1]["content"]


def test_if_the_rewrite_still_invents_the_sentence_is_removed(world, tmp_path):
    bad = 'You draw the blade. "Careful with that thing, friend!" Odo says.'
    agent, _ = make_agent(world, tmp_path, [call("use_item", item="sword"), done(), bad, bad],
                          prepare=lambda s: setattr(s.player, "inventory", ["sword"]))
    outcome = agent.run_turn("draw the sword")
    assert outcome.narration == "You draw the blade."


def test_the_checker_reports_invented_dialogue(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [done(), 'Odo leans in: "The gate is where they slip in."',
                                            'Odo leans in: "The gate is where they slip in."'], prepare=at_merchant)
    event = agent.run_turn("what now").event
    findings = [f for f in check_event(world, event) if f.check == "invented dialogue"]
    assert findings == [], "the guard already removed it before logging"
    event.narration = 'Odo leans in: "The gate is where they slip in."'
    assert [f.check for f in check_event(world, event)] == ["invented dialogue"]


def test_split_gesture_and_strip_quotes():
    assert split_gesture("*nods slowly* Fine blade.") == ("nods slowly", "Fine blade.")
    assert split_gesture('"Fine blade."') == (None, "Fine blade.")
    assert strip_quotes('A. "Made up words here." B.', ["Made up words here."]) == "A. B."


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


def test_questions_for_the_game_master_are_flagged_to_the_narrator(world, tmp_path):
    first = {"addressed_to": "game master", "intent": "question: what to do next", "plan": [], "action": "done"}
    agent, llm = make_agent(world, tmp_path, [first, "The gate is your way forward."], prepare=at_merchant)
    agent.run_turn("what do i do next?")
    assert "PLAYER INTENT: question: what to do next (a question for the game master)" in llm.all_text("narrator")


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
