"""A message the game cannot carry out: she keeps her turn, and is told the real reason (roadmap M1b)."""

import pytest

from gm.core.dice import Dice
from gm.engine.rules.steps import new_social_state
from gm.engine.session.loop import SocialLoop
from tests.rules_world import rules_world
from tests.social_support import Script, act


def send(reading, retry=None):
    """One message whose reading is refused, then refused again: (loop, outcome)."""
    world = rules_world()
    loop = SocialLoop(world, new_social_state(world, "test"), Script([reading, retry or reading]), dice=Dice(scripted=[]))
    return loop, loop.run_round("(scripted)")


@pytest.mark.parametrize(("reading", "reason"), [
    (act("fly"), "that is not something you can do here"),
    (act("give", params={"item": "medicine"}), "it is not clear who or what you mean to give"),
    (act(move="moon"), "it is not clear where you want to go"),
    (act(lines=[{"to": ["nobody"], "words": "Hello."}]), "it is not clear whom you are speaking to"),
    (act(), "it is not clear what you want to do"),
])
def test_a_reading_refused_twice_tells_her_why_and_passes_no_time(reading, reason):
    loop, outcome = send(reading)
    assert outcome.narration == f"Nothing happened: {reason}."
    assert not outcome.time_passed and loop.state.round == 0


def test_a_listener_out_of_earshot_is_named_in_the_reason():
    far = act(lines=[{"to": ["guard"], "volume": "whisper", "basis": "named", "words": "Psst."}])
    _, outcome = send(far)
    assert "the guard would not hear a whisper from there" in outcome.narration


def test_a_reply_that_is_no_reading_at_all_keeps_the_plain_apology():
    _, outcome = send("not json")
    assert "I lost the thread" in outcome.narration
