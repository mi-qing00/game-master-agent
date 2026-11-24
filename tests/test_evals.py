"""The intent evaluation builds each moment correctly and scores replies."""

import json

from gm.evals import CASES, build_messages, engine_outcome, first_action, run_case
from tests.test_agent import FakeLLM


def test_every_case_builds_a_planner_prompt(world):
    for case in CASES:
        messages = build_messages(world, case)
        assert messages[1]["content"].startswith("TURN\nPLAYER: " + case.player_input)


def test_statement_case_carries_odos_question_in_the_journal(world):
    case = next(c for c in CASES if c.name == "statement to Odo")
    content = build_messages(world, case)[1]["content"]
    assert "Speak up, what is it?" in content
    assert '"goblin"' in content, "the goblin is known in this moment"


def test_scoring_counts_acceptable_first_actions(world):
    case = next(c for c in CASES if c.name == "show the gold")
    replies = [json.dumps({"action": "interact", "argument": {"target": "merchant"}}),
               json.dumps({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}}),
               "not json"]
    results = run_case(FakeLLM(replies), world, case, runs=3)
    assert [r["ok"] for r in results] == [True, False, False]
    assert first_action("not json") == "unparseable"


def test_illegal_cases_are_refused_by_the_engine_when_the_planner_calls_the_tool(world):
    """Each illegal case, answered with its acceptable tool call, must produce the refusal its note names."""
    from gm.evals import build_moment

    calls = {
        "attack a friend": ({"action": "attack", "argument": {"target": "merchant"}}, "target_not_hostile"),
        "item not carried": ({"action": "use_item", "argument": {"item": "sword"}}, "item_not_in_inventory"),
        "equip the gold": ({"action": "use_item", "argument": {"item": "gold"}}, "invalid_item_target"),
        "pay the goblin": ({"action": "use_item", "argument": {"item": "gold", "target": "goblin"}},
                           "invalid_item_target"),
        "talk to the goblin": ({"action": "interact", "argument": {"target": "goblin"}}, "not_interactable"),
        "closed gate": ({"action": "move", "argument": {"to": "cave"}}, "gate_closed"),
        "unseen monster": ({"action": "attack", "argument": {"target": "goblin"}}, "unknown_target"),
        "item does not exist": ({"action": "decline", "argument": {"reason": "not_in_world",
                                                                   "request": "power potion"}}, "declined"),
    }
    for case in CASES:
        if case.name in calls:
            proposal, reason = calls[case.name]
            _, state = build_moment(world, case)
            assert engine_outcome(world, state, json.dumps(proposal)) == reason, case.name


def test_planner_prompt_does_not_contain_eval_sentences(world):
    """The eval cases are held out: the prompt must not teach their exact wording."""
    from gm.llm import build_planner_prompt

    prompt = build_planner_prompt(world, 3).lower()
    leaked = [c.player_input for c in CASES if c.player_input.lower().strip('."') in prompt]
    assert leaked == []


def test_planner_prompt_lists_world_items():
    from gm.llm import build_planner_prompt
    from gm.storage import load_world

    world = load_world()
    prompt = build_planner_prompt(world, 3)
    assert "ITEMS that exist in this game: " + ", ".join(sorted(world.items)) in prompt
