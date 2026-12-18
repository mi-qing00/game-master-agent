"""Layer 2: saving and resuming is exact, and a crash cannot corrupt a save."""

import datetime
import os

import pytest

from gm.core.storage import SessionFiles, append_event, save_state
from gm.models import SCHEMA_VERSION, Event
from gm.tool_engine.engine import Game
from gm.tool_engine.scene import describe_scene
from gm.tool_engine.storage import load_state, open_session, read_events
from tests.conftest import NEXT_TO_MERCHANT, VILLAGE_SIDE_OF_GATE, make_game, move_to


def test_save_then_load_is_equal(world, state, tmp_path):
    state.entities["gate"].open = True
    state.player.inventory, state.player.equipped = ["sword"], "sword"
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    path = tmp_path / "state.json"
    save_state(state, path)
    assert load_state(path, world) == state


def test_restart_continues_from_the_saved_turn(world, tmp_path):
    files = SessionFiles("demo", saves_dir=tmp_path)
    state, resumed = open_session(files, world)
    assert resumed is False
    game = make_game(world, state)
    for proposal in (
        {"action": "move", "argument": {"to": "merchant"}},
        {"action": "use_item", "argument": {"item": "gold", "target": "merchant"}},
        {"action": "use_item", "argument": {"item": "sword"}},
    ):
        game.act(proposal)
        files.save(game.state)
    scene_before = describe_scene(game.observe(), resumed=True)

    # "Restart": nothing survives except the files on disk.
    del game, state
    reopened, resumed = open_session(SessionFiles("demo", saves_dir=tmp_path), world)
    assert resumed is True
    assert [j.text for j in reopened.journal][-1] == "You draw the sword."
    assert reopened.player.equipped == "sword"
    assert describe_scene(Game(world, reopened).observe(), resumed=True) == scene_before

    step = make_game(world, reopened).act({"action": "move", "argument": {"to": "gate"}})
    assert step.player.result.ok


def test_crash_mid_save_keeps_the_old_file(world, state, tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    save_state(state, path)
    original = path.read_text()

    changed = state.model_copy(deep=True)
    changed.turn = 99

    def crash(*args, **kwargs):
        raise OSError("power cut")

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(OSError):
        save_state(changed, path)

    assert path.read_text() == original
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"], "temporary file left behind"


def test_events_round_trip(world, state, tmp_path):
    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    observation = game.observe()
    step = game.act({"action": "interact", "argument": {"target": "merchant"}})
    event = Event(
        schema_version=SCHEMA_VERSION,
        session_id="demo",
        index=0,
        timestamp=datetime.datetime.now(datetime.UTC).isoformat(),
        player_input="talk to the merchant",
        observation=observation,
        steps=[step],
        narration="The merchant leans over the counter.",
    )
    path = tmp_path / "events.jsonl"
    append_event(event, path)
    append_event(event.model_copy(update={"index": 1}), path)
    loaded = read_events(path)
    assert [e.index for e in loaded] == [0, 1]
    assert loaded[0] == event
