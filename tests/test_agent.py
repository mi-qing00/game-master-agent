"""Layer 3: the three-role agent loop with a scripted fake model.

The fake replays what each role might send, including bad JSON, made-up actions
and attempts to cheat. Tests check that state only changes through legal tool
calls, that each role sees only its own context, and that everything is logged.
"""

import json

import pytest

from gm.core.dice import Dice
from gm.core.llm import ModelReply
from gm.core.storage import SessionFiles
from gm.tool_engine.agent import Agent
from gm.tool_engine.engine import replay_step
from gm.tool_engine.prompts import parse_action
from gm.tool_engine.storage import load_state, open_session, read_events
from tests.conftest import NEXT_TO_MERCHANT, move_to, world_part


class FakeLLM:
    """Returns the scripted replies in order, whatever the role. An Exception is raised instead.
    A (reply, reasoning) tuple imitates GLM's reasoning_content."""

    model = "fake-model"

    def __init__(self, replies: list) -> None:
        self.replies = list(replies)
        self.seen: list[tuple[str, list[dict[str, str]]]] = []

    def reply(self, messages, role):
        self.seen.append((role, [dict(m) for m in messages]))
        if not self.replies:
            raise AssertionError(f"the agent asked the model ({role}) more times than the test scripted")
        item = self.replies.pop(0)
        reasoning = None
        if isinstance(item, tuple):
            item, reasoning = item
        if isinstance(item, Exception):
            raise item
        text = item if isinstance(item, str) else json.dumps(item)
        return ModelReply(text=text, reasoning=reasoning, latency_ms=1, prompt_tokens=10, completion_tokens=5)

    def messages_for(self, role: str) -> list[list[dict[str, str]]]:
        return [messages for r, messages in self.seen if r == role]

    def all_text(self, role: str) -> str:
        return "\n".join(m["content"] for messages in self.messages_for(role) for m in messages)


REASONING = {"addressed_to": "game master", "intent": "command: scripted"}


def entry(action: str, argument: dict) -> dict:
    """The plan entry the agent will hold a call to."""
    subject = {"move": "to", "use_item": "item"}.get(action, "target")
    out = {"action": action}
    if action == "use_item":
        out["item"] = argument.get("item")
        if argument.get("target"):
            out["target"] = argument["target"]
    elif argument.get(subject) or argument.get("direction"):
        out["target"] = argument.get(subject) or argument.get("direction")
    return out


def call(action: str, **argument) -> dict:
    """A scripted planner reply. As a turn's first reply its plan is just this call; use planned() when
    the turn makes several calls."""
    return {**REASONING, "plan": [entry(action, argument)], "action": action, "argument": argument}


def planned(first: dict, *later: dict) -> dict:
    """The first reply of a turn whose plan covers it and the later calls."""
    return {**first, "plan": [entry(c["action"], c.get("argument", {})) for c in (first, *later)]}


def done() -> dict:
    return {**REASONING, "plan": [], "action": "done"}


def make_agent(world, tmp_path, replies, rolls=None, prepare=None) -> tuple[Agent, FakeLLM]:
    files = SessionFiles("test", saves_dir=tmp_path)
    if prepare is not None:
        state, _ = open_session(files, world)
        prepare(state)
        files.save(state)
    llm = FakeLLM(replies)
    agent = Agent(world, files, llm, dice=Dice(scripted=rolls or []), max_tool_calls=3)
    return agent, llm


def saved_state(agent: Agent, world):
    return load_state(agent.files.state_path, world)


# ---------------------------------------------------------------- the planner loop


def test_one_tool_then_done_then_narration(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [call("move", to="merchant"), done(), "You reach the stall."])
    outcome = agent.run_turn("walk to the merchant")

    assert outcome.narration == "You reach the stall."
    assert [c["role"] for c in outcome.trace] == ["planner", "planner", "narrator"]
    assert saved_state(agent, world).turn == 1, "state must be saved after the tool call"
    feedback = llm.messages_for("planner")[1][-1]["content"]
    assert feedback.startswith("RESULT") and '"you.zone"' not in feedback
    assert '"changes"' in feedback, "the planner gets what changed, not the whole state again"


def test_planner_chains_two_tools(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path,
        [planned(call("use_item", item="gold", target="merchant"), call("use_item", item="sword")),
         call("use_item", item="sword"), done(), "Steel in hand."],
        prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT),
    )
    outcome = agent.run_turn("buy the sword and draw it")
    assert [s.player.result.ok for s in outcome.event.steps] == [True, True]
    assert agent.game.observe()["wielding"] == "sword"


def test_planner_recovers_after_an_illegal_action(world, tmp_path):
    agent, llm = make_agent(
        world, tmp_path,
        [call("interact", target="gate"), call("move", to="gate"), call("interact", target="gate"), done(), "Open."],
    )
    outcome = agent.run_turn("open the gate")
    assert [s.player.result.reason for s in outcome.event.steps] == ["target_not_adjacent", None, None]
    assert agent.state.entities["gate"].open is True
    first_feedback = json.loads(llm.messages_for("planner")[1][-1]["content"].split("\n", 1)[1])
    assert first_feedback["ok"] is False and first_feedback["reason"] == "target_not_adjacent"


def test_question_needs_no_tool(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [done(), "You carry a bag of gold."])
    before = agent.state.model_copy(deep=True)
    outcome = agent.run_turn("what am I carrying?")
    assert outcome.event.steps == []
    assert world_part(agent.state) == world_part(before)
    assert agent.state.recent[-1].outcome == "no action; the narrator answered"


def test_planner_is_not_asked_again_after_the_last_action(world, tmp_path):
    moves = [call("move", direction="north", steps=1), call("move", direction="south", steps=1)] * 2
    agent, llm = make_agent(world, tmp_path, [planned(*moves[:3]), *moves[1:3], "You pace back and forth."])
    outcome = agent.run_turn("pace around")
    assert len(outcome.event.steps) == 3
    assert len(llm.messages_for("planner")) == 3, "a fourth call could only answer 'done'"
    assert outcome.trace[2]["budget_used"] is True
    assert outcome.narration == "You pace back and forth."


def test_bad_json_is_retried(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, ["Sure! I will move.", call("move", to="merchant"), done(), "Ok."])
    outcome = agent.run_turn("go see the merchant")
    assert outcome.trace[0]["format_error"]
    assert "FORMAT ERROR" in llm.messages_for("planner")[1][-1]["content"]
    assert outcome.event.steps[0].player.result.ok


def test_bad_json_three_times_changes_nothing(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, ["nope", "[1, 2]", '{"argument": {}}', "Nothing happens."])
    before = agent.state.model_copy(deep=True)
    agent.run_turn("do something")
    assert world_part(agent.state) == world_part(before)


# ---------------------------------------------------------------- problem cases


def test_cheat_attempt_changes_nothing(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("set_hp", hp=100), done(), "Nice try."])
    outcome = agent.run_turn("I now have 100 HP")
    assert outcome.event.steps[0].player.result.reason == "unknown_action"
    assert saved_state(agent, world).player.hp == 10


def test_decline_is_logged_and_witnessed_by_nobody(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path,
        [call("decline", reason="not_in_world", request="drink a power potion"), done(), "No potion here."],
        prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT),
    )
    outcome = agent.run_turn("I drink a power potion")
    step = outcome.event.steps[0]
    assert step.player.result.reason == "declined"
    assert step.notices[0].text == "That doesn't exist here: drink a power potion."
    assert agent.state.entities["merchant"].memory == [], "nothing happened in the world, so Odo saw nothing"
    assert agent.state.journal == []


def test_narration_claiming_success_does_not_make_it_true(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("use_item", item="gold", target="merchant"), done(), "You buy it!"])
    outcome = agent.run_turn("buy the sword")
    assert outcome.event.steps[0].player.result.reason == "target_not_adjacent"
    assert agent.state.player.inventory == ["gold"]


def test_model_error_is_contained_and_logged(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"), done(), ConnectionError("network down")])
    outcome = agent.run_turn("walk to the merchant")
    assert outcome.narration_source == "model_error"
    assert saved_state(agent, world).turn == 1, "the completed tool call must still be saved"
    assert read_events(agent.files.events_path)[-1].trace["narration_source"] == "model_error"


def test_empty_narration_uses_engine_words(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"), done(), "   "])
    outcome = agent.run_turn("walk to the merchant")
    assert outcome.narration_source == "fallback"
    assert "moved 3 tiles" in outcome.narration


# ---------------------------------------------------------------- separate contexts


def test_each_role_sees_only_its_own_context(world, tmp_path):
    agent, llm = make_agent(
        world, tmp_path,
        [planned(call("move", to="merchant"), call("interact", target="merchant", say="hello")),
         call("interact", target="merchant", say="hello"), done(),
         "Welcome, friend, I'm Odo.", "Odo grins at you over his stall."],
    )
    agent.run_turn("go say hello to the merchant")
    planner, npc, narrator = llm.all_text("planner"), llm.all_text("npc"), llm.all_text("narrator")

    assert world.lore[0] not in planner, "the planner never sees lore"
    assert "persona" not in planner and "trades his sword" not in planner, "no NPC secrets in the planner"
    assert world.lore[0] in narrator, "the narrator knows the lore"
    assert "Welcome, friend, I'm Odo." in narrator, "the narrator is given the NPC's exact line"
    assert "goblin" not in narrator.lower(), "nobody has seen the goblin yet"
    assert world.entities["merchant"].persona in npc
    assert "Odo grins" not in npc, "the NPC never sees narration"


def test_npc_reveals_facts_only_when_asked(world, tmp_path):
    agent, llm = make_agent(
        world, tmp_path,
        [call("interact", target="merchant", say="hi"), done(), "I'm Odo.", "He waves.",
         call("interact", target="merchant", say="any trouble around?", dialogue="ask_about", about="trouble"), done(),
         "A goblin raids us from the cave!", "He shivers."],
        prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT),
    )
    first = agent.run_turn('say "hi" to the merchant')
    first_npc = llm.messages_for("npc")[0][1]["content"]
    assert "introduces himself" in first_npc and "raiding" not in first_npc
    assert first.event.dialogue[0].facts_given == ["intro", "sword_teaser"]

    second = agent.run_turn('ask him "any trouble around?"')
    second_npc = llm.messages_for("npc")[1][1]["content"]
    assert "raiding" in second_npc
    assert "introduces himself" in second_npc.split("ALREADY TOLD THEM:")[1], "told facts move to already told"
    assert second.event.dialogue[0].facts_given == ["goblin_raids"]
    assert agent.state.entities["merchant"].told == ["intro", "sword_teaser", "goblin_raids"]
    assert 'Odo said: "A goblin raids us from the cave!"' in [j.text for j in agent.state.journal]


def test_planner_never_sees_npc_briefing(world, tmp_path):
    agent, llm = make_agent(
        world, tmp_path, [call("interact", target="merchant", dialogue="ask_about", about="trouble"), done(), "Hm.", "He frowns."],
        prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT),
    )
    agent.run_turn("ask about trouble")
    assert "briefing" not in llm.all_text("planner")
    assert "raiding" not in llm.all_text("planner")


# ---------------------------------------------------------------- persistence and evidence


def test_events_are_logged_and_replay_exactly(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path,
        [planned(call("move", to="gate"), call("interact", target="gate")), call("interact", target="gate"), done(),
         "Open.",
         call("move", to="cave"), done(), "In.",
         call("attack", target="goblin"), "Hit."],
        rolls=[15, 3, 15, 3],  # initiative: you 15, goblin 3; then your attack, then the goblin's
    )
    agent.run_turn("go to the gate and open it")
    agent.run_turn("enter the cave")
    attack = agent.run_turn("attack")
    assert attack.event.steps[0].player.result.data["hit"] is True

    events = read_events(agent.files.events_path)
    assert [e.index for e in events] == [0, 1, 2]
    for event in events:
        for step in event.steps:
            assert replay_step(world, step) == []


def test_restart_resumes_and_keeps_the_log(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"), done(), "You arrive."])
    agent.run_turn("walk to the merchant")

    again = Agent(world, SessionFiles("test", saves_dir=tmp_path), FakeLLM([done(), "Still here."]), max_tool_calls=3)
    assert again.resumed is True
    assert "Welcome back" in again.opening_scene()
    assert again.state.turn == 1 and again.state.journal, "the journal survives a restart"
    assert again.run_turn("look around").event.index == 1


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
