"""The intent evaluation builds each moment correctly and scores replies."""

import json

from gm.evals import CASES, build_messages, first_action, run_case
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
