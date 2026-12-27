"""The playtest of 2026-12-27, replayed from its recorded model replies and dice on the world it was played on."""

from pathlib import Path

import pytest

from gm.agents.harness import RecordedClient
from gm.core.dice import Dice
from gm.engine.session.loop import SocialLoop, recorded_replies, replay_round
from gm.engine.session.storage import load_social_world, read_social_events

FIXTURES = Path(__file__).parent / "fixtures" / "playtest_2026_12_27"
WORLD = load_social_world(FIXTURES / "blood_moon_v5.json")
EVENTS = read_social_events(FIXTURES / "events.jsonl")

# When a rule change alters a recorded message on purpose, move its index out of here into a test of its own that
# states the new result and why.
REPLAYS_IDENTICALLY = (1, 2, 3, 6)


@pytest.mark.parametrize("index", REPLAYS_IDENTICALLY)
def test_recorded_message_replays_identically(index):
    assert replay_round(WORLD, EVENTS[index]) == []


def rerun(index):
    """The recorded message played again by today's engine: the new event."""
    old = EVENTS[index]
    loop = SocialLoop(WORLD, old.state_before.model_copy(deep=True), RecordedClient(recorded_replies(old)),
                      dice=Dice(scripted=old.dice))
    return loop.run_round(old.player_input).event


def attempts(event, key):
    return next(call["attempts"] for call in event.calls if call["key"] == key)


def test_message_0_tells_her_who_could_not_hear():
    """Refused twice for earshot, she saw only "I lost the thread there"; now she is told the real reason."""
    assert replay_round(WORLD, EVENTS[0]) == ["narration differs"]
    new = rerun(0)
    assert new.narration == "Nothing happened: the Hunter would not hear a talk from there."
    assert not new.time_passed


def test_message_4_keeps_the_witness_reply_and_drops_the_foreign_judgment():
    """The Chef judged by a category outside his table: dropped by the engine, with no second model call."""
    assert replay_round(WORLD, EVENTS[4]) == ["engine records differ"]
    new = rerun(4)
    assert [r for r in new.records if r not in EVENTS[4].records] == [
        {"kind": "dropped", "round": 4, "npc": "chef", "what": "judgment suspicious toward hunter"}]
    assert (attempts(EVENTS[4], "r4:witness:chef"), attempts(new, "r4:witness:chef")) == (2, 1)


def test_message_5_needs_no_retry_for_a_room_basis_or_a_trailing_comma():
    """The first reading named two people with basis "room"; it is used as it was, with no basis."""
    assert replay_round(WORLD, EVENTS[5]) == ["engine records differ"]
    new = rerun(5)
    for key in ("r5:interpreter:player", "r5:npc:woodcutter"):
        assert (attempts(EVENTS[5], key), attempts(new, key)) == (2, 1)
    assert new.reading["lines"][0]["to"] == ["chef", "innkeeper"] and new.reading["lines"][0]["basis"] is None
