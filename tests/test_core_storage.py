"""Shared storage: saves are atomic, events round-trip, and a session resumes exactly where it stopped."""

import os

import pytest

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
