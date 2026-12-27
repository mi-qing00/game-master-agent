"""The playtest of 2026-12-27, replayed from its recorded model replies and dice on the world it was played on."""

from pathlib import Path

import pytest

from gm.engine.session.loop import replay_round
from gm.engine.session.storage import load_social_world, read_social_events

FIXTURES = Path(__file__).parent / "fixtures" / "playtest_2026_12_27"
WORLD = load_social_world(FIXTURES / "blood_moon_v5.json")
EVENTS = read_social_events(FIXTURES / "events.jsonl")

# When a rule change alters a recorded message on purpose, move its index out of here into a test of its own that
# states the new result and why.
REPLAYS_IDENTICALLY = (0, 1, 2, 3, 4, 5, 6)


@pytest.mark.parametrize("index", REPLAYS_IDENTICALLY)
def test_recorded_message_replays_identically(index):
    assert replay_round(WORLD, EVENTS[index]) == []
