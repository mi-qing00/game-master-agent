"""Modes: exploration allows chained tools, combat one action per message, ended stops play."""

from gm.core.dice import Dice
from gm.core.storage import SessionFiles
from gm.tool_engine.agent import Agent
from gm.tool_engine.storage import open_session
from tests.conftest import CAVE_SIDE_OF_GATE, NEXT_TO_GOBLIN, VILLAGE_SIDE_OF_GATE, make_game, move_to
from tests.test_agent import FakeLLM, call, done, planned


def armed(s):
    s.player.inventory, s.player.equipped = ["sword"], "sword"


def make(world, tmp_path, replies, prepare, rolls=None):
    files = SessionFiles("test", saves_dir=tmp_path)
    state, _ = open_session(files, world)
    prepare(state)
    files.save(state)
    return Agent(world, files, FakeLLM(replies), dice=Dice(scripted=rolls or []), max_tool_calls=3)


def test_combat_starts_when_adjacent_and_rolls_initiative(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    step = make_game(world, state, rolls=[15, 3]).act({"action": "move", "argument": {"to": "cave"}})
    assert step.state_after.mode == "combat", "the goblin chased the player and is now adjacent"
    assert step.initiative == {"player": 15, "goblin": 3}
    assert step.state_after.initiative == ["player", "goblin"]
    assert [m.proposal["action"] for m in step.monsters] == ["move"], "it moved, then combat began: no attack"
    assert step.notices[0].text == ("Combat begins. Initiative: you 15, the goblin 3. You act first. "
                                    "Everyone gets one action per round.")
    assert step.state_after.player.hp == step.state_before.player.hp


def test_walking_into_the_cave_alone_does_not_start_combat(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    move_to(state, "goblin", (9, 3))
    state.entities["goblin"].hp = 5
    step = make_game(world, state).act({"action": "move", "argument": {"direction": "east", "steps": 1}})
    assert step.state_after.mode == "exploration", "combat starts on contact, not on seeing the cave"


def test_ties_go_to_the_player(world, state):
    move_to(state, "player", (6, 2))
    state.entities["gate"].open = True
    step = make_game(world, state, rolls=[9, 9]).act({"action": "move", "argument": {"direction": "east", "steps": 1}})
    assert step.state_after.initiative == ["player", "goblin"]


def test_the_winner_of_initiative_acts_first_each_round(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    game = make_game(world, state, rolls=[3, 15, 18, 15])  # initiative you 3, goblin 15; goblin hits, you hit
    game.act({"action": "move", "argument": {"to": "cave"}})
    assert game.state.initiative == ["goblin", "player"]
    round_one = game.act({"action": "attack", "argument": {"target": "goblin"}})
    assert round_one.monsters_first == 1 and len(round_one.monsters) == 1, "the goblin acts once, before you"
    assert [n.text for n in round_one.notices][:2] == [
        "The goblin attacks you: roll 18 vs 11, a solid hit, 1 damage.",
        "You attack the goblin: roll 15 vs 8, a solid hit, 1 damage.",
    ]
    assert game.state.round == 2


def test_a_refused_action_in_combat_passes_no_time(world, state):
    state.entities["gate"].open = True
    move_to(state, "player", NEXT_TO_GOBLIN)
    game = make_game(world, state)
    before = game.state.model_copy(deep=True)
    step = game.act({"action": "use_item", "argument": {"item": "sword"}})  # not carried
    assert step.player.result.reason == "item_not_in_inventory"
    assert step.monsters == [], "nobody acts when no time passes"
    assert game.state == before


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


def test_a_move_that_starts_combat_leaves_the_player_their_action(world, tmp_path):
    def prepare(s):
        s.entities["gate"].open = True
        move_to(s, "player", VILLAGE_SIDE_OF_GATE)
    agent = make(world, tmp_path, [planned(call("move", to="cave"), call("attack", target="goblin")),
                                   call("attack", target="goblin"), "In."], prepare,
                 rolls=[15, 3, 15, 3])
    outcome = agent.run_turn("charge in and attack")
    assert [s.player.proposal["action"] for s in outcome.event.steps] == ["move", "attack"]
    assert outcome.trace[1]["budget_used"] is True, "the attack was the one combat action of round 1"
    assert outcome.narration == "In."


def test_actions_beyond_the_round_are_reported_not_dropped(world, tmp_path):
    def prepare(s):
        armed(s)
        s.entities["gate"].open = True
        move_to(s, "player", NEXT_TO_GOBLIN)
    first = {"addressed_to": "game master", "intent": "command: attack 3 times",
             "plan": [{"action": "attack", "target": "goblin"}] * 3,
             "action": "attack", "argument": {"target": "goblin"}}
    agent = make(world, tmp_path, [first, "Steel rings."], prepare, rolls=[2, 2])
    outcome = agent.run_turn("hit it three times")
    assert len(outcome.event.steps) == 1
    assert outcome.notices[-1].text == ("Not done yet: attack goblin, attack goblin. "
                                        "In combat everyone gets one action per round.")
    assert agent.state.recent[-1].outcome.endswith("not done: attack goblin, attack goblin")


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
