"""The live system log: records appear in order while a round runs, listeners see exactly what is written,
and a crash mid-round still leaves the record of how far it got."""

import pytest

from gm.core.dice import Dice
from gm.core.live import format_record, read_live
from gm.core.storage import SessionFiles
from gm.engine.session.loop import SocialLoop
from gm.engine.session.storage import open_social, read_social_events
from tests.rules_world import rules_world
from tests.social_support import Script, act

NOTHING = act("inspect", params={"target": "hearth"})


class Crash(BaseException):
    """Stands in for Ctrl-C or the process being killed: not an Exception, so nothing catches it."""


class CrashingScript(Script):
    """Plays normally until the round named, then dies on that round's interpreter call."""

    def __init__(self, player, crash_round: int) -> None:
        super().__init__(player)
        self.crash_round = crash_round

    def reply_for(self, key, messages, role):
        if key.startswith(f"r{self.crash_round}:interpreter"):
            raise Crash()
        return super().reply_for(key, messages, role)


def _loop(tmp_path, script, listeners=None) -> tuple[SocialLoop, SessionFiles]:
    files = SessionFiles("live", saves_dir=tmp_path)
    world = rules_world()
    state, _ = open_social(files, world)
    return SocialLoop(world, state, script, dice=Dice(scripted=[10] * 40), files=files, listeners=listeners), files


def test_listeners_get_exactly_what_is_written_in_order(tmp_path):
    seen = []
    loop, files = _loop(tmp_path, Script([NOTHING]), listeners=[seen.append])
    loop.run_round("look at the hearth")

    records = read_live(files.live_path)
    assert records == seen, "listeners get exactly what is written to live.jsonl"
    assert records[0]["source"] == "turn" and records[0]["text"] == 'input "look at the hearth"'
    assert records[-1]["source"] == "turn" and records[-1]["text"].startswith("done: ")
    assert "save" in [r["source"] for r in records]
    assert {r["turn"] for r in records} == {1}, "the first message is turn 1"
    assert format_record(records[0]).split()[1:3] == ["[1]", "turn"]


def test_a_crash_mid_round_keeps_the_finished_rounds_and_shows_how_far_it_got(tmp_path):
    loop, files = _loop(tmp_path, CrashingScript([NOTHING, NOTHING], crash_round=2))
    loop.run_round("look at the hearth")
    with pytest.raises(Crash):
        loop.run_round("look again")

    assert [e.round for e in read_social_events(files.events_path)] == [1], "the crashed round wrote no event"
    reopened, _ = open_social(files, rules_world())
    assert reopened.round == 1, "the save is the last finished round"
    records = read_live(files.live_path)
    assert records[-1]["turn"] == 2, "the live log shows the round that was running"
    assert any(r["text"] == 'input "look again"' for r in records)
