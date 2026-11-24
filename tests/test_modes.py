"""Modes: exploration allows chained tools, combat one action per message, ended stops play."""

from gm.agent import Agent
from gm.dice import Dice
from gm.storage import SessionFiles
from tests.conftest import CAVE_SIDE_OF_GATE, NEXT_TO_GOBLIN, VILLAGE_SIDE_OF_GATE, make_game, move_to
from tests.test_agent import FakeLLM, call, done


def armed(s):
    s.player.inventory, s.player.equipped = ["sword"], "sword"


def make(world, tmp_path, replies, prepare, rolls=None):
    files = SessionFiles("test", saves_dir=tmp_path)
    state, _ = files.open(world)
    prepare(state)
    files.save(state)
    return Agent(world, files, FakeLLM(replies), dice=Dice(scripted=rolls or []), max_tool_calls=3)


def test_entering_the_cave_starts_combat(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    step = make_game(world, state).act({"action": "move", "argument": {"to": "cave"}})
    assert step.state_after.mode == "combat"
    assert "Combat begins. One action per turn." in [n.text for n in step.notices]


def test_combat_allows_one_action_per_message(world, tmp_path):
    def prepare(s):
        s.entities["gate"].open = True
        move_to(s, "player", NEXT_TO_GOBLIN)
    agent = make(world, tmp_path, [call("attack", target="goblin"), "You trade blows."], prepare, rolls=[1, 1])
    assert agent.state.mode == "combat"
    outcome = agent.run_turn("attack the goblin")
    assert len(outcome.event.steps) == 1
    assert [c["role"] for c in outcome.trace] == ["planner", "narrator"], "no extra 'done' call"
    assert outcome.trace[0]["budget_used"] is True
    assert outcome.narration == "You trade blows."


def test_budget_drops_when_combat_starts_mid_message(world, tmp_path):
    def prepare(s):
        s.entities["gate"].open = True
        move_to(s, "player", VILLAGE_SIDE_OF_GATE)
    agent = make(world, tmp_path, [call("move", to="cave"), "In."], prepare)
    outcome = agent.run_turn("charge in and attack")
    assert [s.player.proposal["action"] for s in outcome.event.steps] == ["move"]
    assert outcome.trace[0]["budget_used"] is True, "combat started, so the budget fell to 1 and was used"
    assert outcome.narration == "In."


def test_victory_ends_the_game_and_writes_an_epilogue(world, tmp_path):
    def prepare(s):
        armed(s)
        s.entities["goblin"].hp = 2
        move_to(s, "player", NEXT_TO_GOBLIN)
    agent = make(world, tmp_path, [call("attack", target="goblin"), "The goblin falls.",
                                   "The village cheers your name."], prepare, rolls=[20])
    outcome = agent.run_turn("strike")
    assert agent.ended
    assert "Victory! Every monster has fallen." in [n.text for n in outcome.notices]
    ending = agent.epilogue()
    assert ending.narration == "The village cheers your name."
    summary = ending.event.observation["summary"]
    assert summary["outcome"] == "victory"
    assert summary["attacks"] == {"hits": 1, "misses": 0, "damage_dealt": 3}
    assert agent.stored_epilogue() == "The village cheers your name."


def test_epilogue_survives_a_model_failure(world, tmp_path):
    def prepare(s):
        armed(s)
        s.entities["goblin"].hp = 1
        move_to(s, "player", NEXT_TO_GOBLIN)
    agent = make(world, tmp_path, [call("attack", target="goblin"), "Down it goes.", ConnectionError("down")],
                 prepare, rolls=[20])
    agent.run_turn("strike")
    ending = agent.epilogue()
    assert ending.narration_source == "model_error"
    assert ending.narration.startswith("Victory after")


def test_no_tools_after_the_game_has_ended(world, tmp_path):
    def prepare(s):
        s.entities["goblin"].hp = 0
        move_to(s, "player", CAVE_SIDE_OF_GATE)
    agent = make(world, tmp_path, [call("move", to="merchant"), done(), "It is over."], prepare)
    assert agent.ended
    outcome = agent.run_turn("walk to the merchant")
    assert outcome.event.steps == []
    assert outcome.trace[0]["refused"] == "over budget in ended mode"


def test_epilogue_is_built_from_the_engine_journal(world, tmp_path):
    def prepare(s):
        armed(s)
        s.entities["goblin"].hp = 2
        move_to(s, "player", NEXT_TO_GOBLIN)
    agent = make(world, tmp_path, [call("attack", target="goblin"), done(), "It falls.", "The end."], prepare, rolls=[20])
    agent.run_turn("strike")
    agent.epilogue()
    epilogue_input = agent.llm.messages_for("epilogue")[0][1]["content"]
    assert "You attack the goblin and hit." in epilogue_input
    assert "The goblin falls, defeated." in epilogue_input
    assert world.lore[0] in agent.llm.messages_for("epilogue")[0][0]["content"]
