"""The live system log: records appear in order, while the turn runs, and survive a crash."""

import pytest

from gm.core.live import format_record, read_live
from gm.tool_engine.storage import load_state, read_events
from tests.conftest import NEXT_TO_MERCHANT, move_to
from tests.test_agent import FakeLLM, call, done, make_agent


def sources(records):
    return [r["source"] for r in records]


def test_a_turn_is_logged_step_by_step_in_order(world, tmp_path):
    seen = []
    agent, _ = make_agent(world, tmp_path, [call("move", to="merchant"), done(), "You reach the stall."])
    agent.live.listeners.append(seen.append)
    agent.run_turn("walk to the merchant")

    records = read_live(agent.files.live_path)
    assert records == seen, "listeners get exactly what is written to live.jsonl"
    assert sources(records) == [
        "turn",                 # input
        "planner", "planner",   # asking, reply
        "agent", "agent",       # what the planner read: addressed to, and the plan
        "engine", "save",       # verdict, save after the step
        "agent",                # actions left, result sent back
        "planner", "planner",   # asking, done
        "narrator", "narrator",
        "turn",                 # done
    ]
    assert records[0]["text"] == 'input "walk to the merchant"'
    assert records[2]["text"].startswith('-> move {"to": "merchant"}')
    assert records[3]["text"] == "addressed to: game master"
    assert records[4]["text"] == "plan: move to merchant"
    assert records[5]["text"].startswith("LEGAL move\n") and "\nplayer.pos: [1, 3] → [2, 1]" in records[5]["text"]
    assert records[-1]["text"].startswith("done: 3 model calls, 1 tool calls")
    assert {r["turn"] for r in records} == {1}, "the first message is turn 1, as in the journal"
    assert format_record(records[5]).split()[1:3] == ["[1]", "engine"]


def test_a_refusal_says_the_state_did_not_change(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("attack", target="merchant"), done(), "No."],
                          prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT))
    agent.run_turn("attack the merchant")
    engine = [r for r in read_live(agent.files.live_path) if r["source"] == "engine"]
    assert engine[0]["text"].startswith("REFUSED attack (target_not_hostile)")
    assert engine[0]["text"].endswith("state unchanged")
    assert engine[0]["data"]["ok"] is False


def test_npc_speech_is_logged_when_recorded(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("interact", target="merchant", say="hello"), done(),
                                            "Welcome, traveler.", "Odo greets you."],
                          prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT))
    agent.run_turn('"hello"')
    texts = [r["text"] for r in read_live(agent.files.live_path)]
    assert 'says "Welcome, traveler."  [1 ms]' in texts
    assert any(t.startswith("Odo's line recorded as fact") for t in texts)


class Crash(BaseException):
    """Stands in for Ctrl-C or the process being killed: not an Exception, so nothing catches it."""


class CrashingLLM(FakeLLM):
    def reply(self, messages, role):
        if self.replies and self.replies[0] == "CRASH":
            raise Crash()
        return super().reply(messages, role)


def test_a_crash_mid_turn_still_leaves_the_steps_in_the_live_log(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [])
    agent.llm = CrashingLLM([call("move", to="merchant"), "CRASH"])
    with pytest.raises(Crash):
        agent.run_turn("walk to the merchant")

    assert read_events(agent.files.events_path) == [], "the turn never finished, so no event was written"
    moved = load_state(agent.files.state_path, world).player.pos
    assert tuple(moved) != tuple(world.player_start.pos), "but the step was saved"
    records = read_live(agent.files.live_path)
    assert [r["source"] for r in records][-3:] == ["save", "agent", "planner"], "it shows how far the turn got"
    assert records[-1]["text"] == "asking the planner model"
    assert any(r["text"].startswith("LEGAL move") for r in records), "and why the state moved"


def test_the_epilogue_is_logged_as_its_own_turn(world, tmp_path):
    def prepare(s):
        s.entities["gate"].open = True
        s.player.inventory, s.player.equipped = ["sword"], "sword"
        s.entities["goblin"].hp = 1
        move_to(s, "player", (7, 2))
        move_to(s, "goblin", (8, 2))
    agent, _ = make_agent(world, tmp_path, [call("attack", target="goblin"), "It falls.", "Peace returns."],
                          rolls=[20], prepare=prepare)
    agent.run_turn("strike")
    agent.epilogue()
    records = read_live(agent.files.live_path)
    epilogue = [r for r in records if r["turn"] == 2]
    assert epilogue[0]["text"] == 'input "(epilogue)"'
    assert "epilogue" in sources(epilogue)
