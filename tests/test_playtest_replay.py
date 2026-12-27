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
REPLAYS_IDENTICALLY = (1,)


@pytest.mark.parametrize("index", REPLAYS_IDENTICALLY)
def test_recorded_message_replays_identically(index):
    assert replay_round(WORLD, EVENTS[index]) == []


def rerun(index, extra_dice=()):
    """The recorded message played again by today's engine: the new event. `extra_dice` are for rolls the
    recording never needed."""
    old = EVENTS[index]
    loop = SocialLoop(WORLD, old.state_before.model_copy(deep=True), RecordedClient(recorded_replies(old)),
                      dice=Dice(scripted=[*old.dice, *extra_dice]))
    return loop.run_round(old.player_input).event


def attempts(event, key):
    return next(call["attempts"] for call in event.calls if call["key"] == key)


def test_message_0_tells_her_who_could_not_hear():
    """Refused twice for earshot, she saw only "I lost the thread there"; now she is told the real reason."""
    assert replay_round(WORLD, EVENTS[0]) == ["state_after differs", "narration differs"]
    new = rerun(0)
    assert new.narration == "Nothing happened: the Hunter would not hear a talk from there."
    assert not new.time_passed
    assert (new.state_after.recent, new.state_after.last_refused.told) == ([], new.narration)  # D64


def test_message_2_the_woodcutters_answer_reaches_the_hunter_who_is_still_there():
    """He spoke to the Hunter and the Innkeeper, who had just left, and lost every word (D65). Heard now, the
    words also try to persuade the Hunter: one roll the recording never needed."""
    new = rerun(2, extra_dice=[1])
    line = next(li for li in new.lines if li["speaker"] == "woodcutter")
    assert line["to"] == ["hunter"] and "Cut on my own axe" in line["words"]
    assert new.dice == [*EVENTS[2].dice, 1]


def assert_never_happened(index, told):
    """D64: the world is as it was before the message, she keeps the turn, and only the interpreter was called."""
    new, before = rerun(index), EVENTS[index].state_before
    slot = {"last_refused"}
    assert new.state_after.model_dump(exclude=slot) == before.model_dump(exclude=slot)
    assert not new.time_passed and new.narration == told
    assert {call["role"] for call in new.calls} == {"planner"}


def test_message_3_a_stabbing_no_rule_allows_leaves_no_trace():
    """It was a declined violent attempt: a round passed, witnesses reacted, and nothing she asked for happened."""
    assert EVENTS[3].time_passed
    assert_never_happened(3, "You can't do that: Stabbing the Innkeeper in the heart is a killing, and no deed allows "
                             "it; she may take the silver knife and shout, but not stab.")


def test_message_6_words_to_people_she_walks_away_from_leave_her_where_she_was():
    """Her walk to the hall happened, her words to the people behind her did not, and the round was gone. The
    walk and the words contradict each other, so the reading is sent back; the recording holds no second reply."""
    assert EVENTS[6].time_passed
    assert_never_happened(6, "Nothing happened: the Hunter is not in the hall with Red Riding Hood.")


def test_message_4_keeps_the_witness_reply_and_drops_the_foreign_judgment():
    """The Chef judged by a category outside his table: dropped by the engine, with no second model call."""
    assert replay_round(WORLD, EVENTS[4]) == ["engine records differ"]
    new = rerun(4)
    assert [r for r in new.records if r not in EVENTS[4].records] == [
        {"kind": "dropped", "round": 4, "npc": "chef", "what": "judgment suspicious toward hunter"}]
    assert (attempts(EVENTS[4], "r4:witness:chef"), attempts(new, "r4:witness:chef")) == (2, 1)


def test_message_5_needs_no_retry_for_a_room_basis_or_a_trailing_comma():
    """The first reading named two people with basis "room"; it is used as it was, with no basis. The Woodcutter's
    words to the Hunter, who had left, are still unsaid; he is now told so plainly (D65)."""
    assert replay_round(WORLD, EVENTS[5]) == ["state_after differs", "engine records differ"]
    new = rerun(5)
    for key in ("r5:interpreter:player", "r5:npc:woodcutter"):
        assert (attempts(EVENTS[5], key), attempts(new, key)) == (2, 1)
    assert new.reading["lines"][0]["to"] == ["chef", "innkeeper"] and new.reading["lines"][0]["basis"] is None
    assert new.state_after.characters["woodcutter"].last_turn.result == "your words reached no one"
