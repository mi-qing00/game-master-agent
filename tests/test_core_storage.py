"""Shared storage: saves are atomic, events round-trip, and a session resumes exactly where it stopped."""

import os
from datetime import datetime

import pytest

from gm.core import storage
from gm.core.dice import Dice
from gm.core.storage import SessionFiles, WorldMismatchError, append_event, read_json, save_state
from gm.engine.models.world import SOCIAL_SCHEMA_VERSION, SocialState
from gm.engine.session.loop import SocialLoop
from gm.engine.session.storage import open_social, read_social_events
from tests.rules_world import fresh_rules, rules_world
from tests.social_support import Script, act

NOTHING = act("inspect", params={"target": "hearth"})


def _play_one_round(files: SessionFiles) -> SocialLoop:
    world = rules_world()
    state, _ = open_social(files, world)
    loop = SocialLoop(world, state, Script([NOTHING]), dice=Dice(scripted=[10] * 20), files=files)
    loop.run_round("look at the hearth")
    return loop


def test_save_then_load_is_equal(tmp_path):
    _, state = fresh_rules()
    state.round = 3
    path = tmp_path / "state.json"
    save_state(state, path)
    assert SocialState.model_validate(read_json(path)) == state


def test_crash_mid_save_keeps_the_old_file(tmp_path, monkeypatch):
    _, state = fresh_rules()
    path = tmp_path / "state.json"
    save_state(state, path)
    original = path.read_text()
    changed = state.model_copy(update={"round": 99})

    def crash(*args, **kwargs):
        raise OSError("power cut")

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(OSError):
        save_state(changed, path)

    assert path.read_text() == original
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"], "temporary file left behind"


def test_events_round_trip(tmp_path):
    files = SessionFiles("demo", saves_dir=tmp_path)
    _play_one_round(files)
    event = read_social_events(files.events_path)[0]
    copy_path = tmp_path / "copy.jsonl"
    append_event(event, copy_path)
    append_event(event.model_copy(update={"index": 1}), copy_path)
    loaded = read_social_events(copy_path)
    assert [e.index for e in loaded] == [0, 1]
    assert loaded[0] == event


def test_restart_continues_from_the_saved_round(tmp_path):
    files = SessionFiles("demo", saves_dir=tmp_path)
    state, resumed = open_social(files, rules_world())
    assert resumed is False
    played = _play_one_round(files).state

    reopened, resumed = open_social(SessionFiles("demo", saves_dir=tmp_path), rules_world())
    assert resumed is True
    assert reopened == played
    assert reopened.round == 1


def test_a_save_from_another_world_version_is_refused(tmp_path):
    files = SessionFiles("demo", saves_dir=tmp_path)
    _play_one_round(files)
    newer = rules_world().model_copy(update={"world_version": rules_world().world_version + 1})
    with pytest.raises(WorldMismatchError, match="saved for"):
        open_social(files, newer)


def test_a_save_in_an_older_format_is_refused_by_name(tmp_path):
    files = SessionFiles("demo", saves_dir=tmp_path)
    _, state = fresh_rules()
    save_state(state.model_copy(update={"schema_version": SOCIAL_SCHEMA_VERSION - 1}), files.state_path)
    with pytest.raises(WorldMismatchError, match="--new"):
        open_social(files, rules_world())


@pytest.mark.parametrize("session_id", ["demo", "archive"])
def test_archive_keeps_every_file_and_the_new_session_starts_clean(tmp_path, session_id):
    files = SessionFiles(session_id, saves_dir=tmp_path)
    _play_one_round(files)
    before = {p.name: p.read_bytes() for p in files.folder.iterdir()}

    archived = files.archive()

    assert archived is not None
    assert {p.name: p.read_bytes() for p in archived.iterdir()} == before
    state, resumed = open_social(files, rules_world())
    assert (resumed, state.round, files.next_event_index()) == (False, 0, 0)


def test_archives_made_in_the_same_second_all_survive(tmp_path, monkeypatch):
    class FrozenClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 2, 3, 4, 5, tzinfo=tz)

    monkeypatch.setattr(storage, "datetime", FrozenClock)
    files = SessionFiles("demo", saves_dir=tmp_path)
    archives = []
    for content in ("first", "second", "third"):
        files.folder.mkdir()
        files.state_path.write_text(content)  # not a readable save: archiving never parses it
        archives.append(files.archive())

    assert [(a / "state.json").read_text() for a in archives] == ["first", "second", "third"]


def test_archive_with_no_session_does_nothing(tmp_path):
    assert SessionFiles("demo", saves_dir=tmp_path).archive() is None
    assert list(tmp_path.iterdir()) == []
