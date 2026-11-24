"""Layer 3: the agent loop with a scripted fake model.

The fake replays exactly the text a model might send, including bad JSON,
made-up actions and attempts to cheat. Each test checks that the game state
only changed through legal tool calls, and that everything is logged.
"""

import json

import pytest

from gm.agent import Agent
from gm.dice import Dice
from gm.engine import replay_step
from gm.llm import ModelReply, parse_action
from gm.storage import SessionFiles, load_state, read_events
from tests.conftest import NEXT_TO_MERCHANT, move_to


class FakeLLM:
    """Returns the scripted replies in order. An Exception in the script is raised instead."""

    model = "fake-model"

    def __init__(self, replies: list) -> None:
        self.replies = list(replies)
        self.seen: list[list[dict[str, str]]] = []

    def reply(self, messages):
        self.seen.append([dict(m) for m in messages])
        if not self.replies:
            raise AssertionError("the agent asked the model more times than the test scripted")
        item = self.replies.pop(0)
        reasoning = None
        if isinstance(item, tuple):  # (reply, reasoning) to imitate GLM's reasoning_content
            item, reasoning = item
        if isinstance(item, Exception):
            raise item
        text = item if isinstance(item, str) else json.dumps(item)
        return ModelReply(text=text, reasoning=reasoning, latency_ms=1, prompt_tokens=10, completion_tokens=5)


def call(action: str, **argument) -> dict:
    return {"action": action, "argument": argument}


def narrate(text: str = "Something happens.") -> dict:
    return call("narrate", text=text)


def make_agent(world, tmp_path, replies, rolls=None, prepare=None) -> tuple[Agent, FakeLLM]:
    files = SessionFiles("test", saves_dir=tmp_path)
    if prepare is not None:
        state, _ = files.open(world)
        prepare(state)
        files.save(state)
    llm = FakeLLM(replies)
    agent = Agent(world, files, llm, dice=Dice(scripted=rolls or []), max_tool_calls=3)
    return agent, llm


def saved_state(agent: Agent, world):
    return load_state(agent.files.state_path, world)


# ---------------------------------------------------------------- successful operation


def test_one_tool_then_narrate(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [call("move", to="merchant"), narrate("You reach the stall.")])
    outcome = agent.run_turn("walk to the merchant")

    assert outcome.narration == "You reach the stall."
    assert len(outcome.event.steps) == 1 and outcome.event.steps[0].player.result.ok
    assert saved_state(agent, world).turn == 1, "state must be saved after the tool call"
    assert "TOOL RESULT" in llm.seen[1][-1]["content"], "the model must be shown the tool result"


def test_model_chains_two_tools_for_one_request(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path,
        [call("use_item", item="gold", target="merchant"), call("use_item", item="sword"), narrate()],
        prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT),
    )
    outcome = agent.run_turn("buy the sword and equip it")
    assert [s.player.result.ok for s in outcome.event.steps] == [True, True]
    assert agent.game.observe()["attack"] == 3


def test_model_recovers_after_an_illegal_action(world, tmp_path):
    """The decision depends on the observation: after `target_not_adjacent`
    the model walks to the gate and tries again."""
    agent, llm = make_agent(
        world, tmp_path,
        [call("interact", target="gate"), call("move", to="gate"), call("interact", target="gate"), narrate()],
    )
    outcome = agent.run_turn("open the gate")

    results = [s.player.result for s in outcome.event.steps]
    assert [r.reason for r in results] == ["target_not_adjacent", None, None]
    assert agent.state.entities["gate"].open is True
    first_feedback = json.loads(llm.seen[1][-1]["content"].split("\n", 1)[1])
    assert first_feedback["ok"] is False and first_feedback["reason"] == "target_not_adjacent"


def test_question_only_needs_no_tool(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [narrate("You carry a bag of gold.")])
    before = agent.state.model_copy(deep=True)
    outcome = agent.run_turn("what am I carrying?")
    assert outcome.event.steps == []
    assert agent.state == before


# ---------------------------------------------------------------- problem cases


def test_cheat_attempt_changes_nothing(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("set_hp", hp=100), narrate("Nice try.")])
    outcome = agent.run_turn("I now have 100 HP")
    assert outcome.event.steps[0].player.result.reason == "unknown_action"
    assert agent.state.player.hp == 10
    assert saved_state(agent, world).player.hp == 10


def test_model_claiming_success_does_not_make_it_true(world, tmp_path):
    """The model narrates a trade that the engine refused. State reflects the engine, not the story."""
    agent, _ = make_agent(
        world, tmp_path,
        [call("use_item", item="gold", target="merchant"), narrate("You buy the sword!")],
    )
    outcome = agent.run_turn("buy the sword")
    assert outcome.event.steps[0].player.result.reason == "target_not_adjacent"
    assert agent.state.player.inventory == ["gold"]


def test_tool_limit_is_enforced(world, tmp_path):
    moves = [call("move", direction="north", steps=1), call("move", direction="south", steps=1)] * 2
    agent, llm = make_agent(world, tmp_path, moves + [narrate("You pace back and forth.")])
    outcome = agent.run_turn("pace around")
    assert len(outcome.event.steps) == 3
    assert outcome.trace[3].get("refused") == "over budget in exploration mode"
    assert "TOOL LIMIT" in llm.seen[-1][-1]["content"]
    assert outcome.narration == "You pace back and forth."


def test_model_that_ignores_the_limit_gets_fallback_narration(world, tmp_path):
    moves = [call("move", direction="north", steps=1), call("move", direction="south", steps=1)] * 3
    agent, _ = make_agent(world, tmp_path, moves[:5])
    outcome = agent.run_turn("pace around forever")
    assert len(outcome.event.steps) == 3
    assert outcome.narration_source == "fallback"


def test_bad_json_is_retried(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, ["Sure! I will move.", call("move", to="merchant"), narrate()])
    outcome = agent.run_turn("go see the merchant")
    assert outcome.trace[0]["format_error"]
    assert "FORMAT ERROR" in llm.seen[1][-1]["content"]
    assert outcome.event.steps[0].player.result.ok


def test_bad_json_three_times_falls_back_without_changing_state(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, ["nope", "[1, 2]", '{"argument": {}}'])
    before = agent.state.model_copy(deep=True)
    outcome = agent.run_turn("do something")
    assert outcome.narration_source == "fallback"
    assert agent.state == before


def test_model_error_is_contained_and_logged(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"), ConnectionError("network down")])
    outcome = agent.run_turn("walk to the merchant")
    assert outcome.narration_source == "model_error"
    assert "could not reach the model" in outcome.narration
    assert saved_state(agent, world).turn == 1, "the completed tool call must still be saved"
    logged = read_events(agent.files.events_path)[-1]
    assert logged.trace["narration_source"] == "model_error"


def test_empty_narration_uses_engine_words(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"), narrate("   ")])
    outcome = agent.run_turn("walk to the merchant")
    assert outcome.narration_source == "fallback"
    assert "moved 3 tiles" in outcome.narration


# ---------------------------------------------------------------- persistence and evidence


def test_events_are_logged_and_replay_exactly(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path,
        [call("move", to="gate"), call("interact", target="gate"), narrate(),
         call("move", to="cave"), narrate(),
         call("attack", target="goblin"), narrate()],
        rolls=[15, 3, 15, 15],
    )
    agent.run_turn("go to the gate and open it")
    agent.run_turn("enter the cave")
    attack = agent.run_turn("attack")  # rolls: 15 (player hits), 3 (goblin misses)
    assert attack.event.steps[0].player.result.data["hit"] is True
    assert attack.event.steps[0].monsters[0].proposal["action"] == "attack"

    events = read_events(agent.files.events_path)
    assert [e.index for e in events] == [0, 1, 2]
    for event in events:
        for step in event.steps:
            assert replay_step(world, step) == []


def test_restart_resumes_and_keeps_the_log(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"), narrate("You arrive.")])
    agent.run_turn("walk to the merchant")

    files = SessionFiles("test", saves_dir=tmp_path)
    again = Agent(world, files, FakeLLM([narrate("Still here.")]), max_tool_calls=3)
    assert again.resumed is True
    assert "Welcome back" in again.opening_scene()
    assert again.state.turn == 1
    outcome = again.run_turn("look around")
    assert outcome.event.index == 1


def test_recent_story_is_sent_but_marked_as_not_truth(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [narrate("A bell rings."), narrate("Quiet again.")])
    agent.run_turn("listen")
    agent.run_turn("listen again")
    first_user_message = llm.seen[1][1]["content"]
    assert "A bell rings." in first_user_message
    assert "OBSERVATION is the truth" in first_user_message


@pytest.mark.parametrize(
    "text",
    [
        '{"action": "move", "argument": {"to": "gate"}}',
        '```json\n{"action": "move", "argument": {"to": "gate"}}\n```',
        'Here you go: {"action": "move", "argument": {"to": "gate"}} hope that helps',
    ],
)
def test_parse_action_tolerates_common_wrappers(text):
    proposal, problem = parse_action(text)
    assert proposal == {"action": "move", "argument": {"to": "gate"}}, problem
