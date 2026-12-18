"""Layer 0: every file matches its contract, and bad files fail loudly."""

import copy
import json

import pytest
from pydantic import ValidationError

from gm.core.storage import WorldMismatchError, save_state
from gm.models import World
from gm.tool_engine.migrations import SchemaVersionError
from gm.tool_engine.storage import load_state, load_world
from tests.conftest import ROOT


def test_shipped_world_is_valid(world):
    assert world.world_id == "village-and-cave"
    assert set(world.entities) == {"merchant", "gate", "goblin"}


@pytest.mark.parametrize(
    "mutate, expected_in_error",
    [
        (lambda d: d["entities"]["goblin"].update(colour="green"), "colour"),
        (lambda d: d["items"]["sword"]["effect"].pop("attack_bonus"), "attack_bonus"),
        (lambda d: d["entities"]["goblin"].update(behavior="dance"), "behavior"),
        (lambda d: d["items"]["gold"]["effect"].update(type="explode"), "type"),
        (lambda d: d["entities"]["merchant"].update(pos=[0, 0]), "not a floor tile"),
        (lambda d: d["entities"]["goblin"].update(home_zone="castle"), "home_zone"),
        (lambda d: d["entities"]["merchant"]["sells"].update(potion="gold"), "unknown item"),
        (lambda d: d["map"].append("####"), "length"),
    ],
    ids=["unknown-field", "missing-bonus", "unknown-behavior", "unknown-effect",
         "entity-on-wall", "unknown-zone", "unknown-item", "ragged-map"],
)
def test_bad_world_is_rejected_with_the_field_named(world_data, mutate, expected_in_error):
    data = copy.deepcopy(world_data)
    mutate(data)
    with pytest.raises(ValidationError) as excinfo:
        World.model_validate(data)
    assert expected_in_error in str(excinfo.value)


def test_newer_schema_version_is_refused(world_data, tmp_path):
    world_data["schema_version"] = 99
    path = tmp_path / "world.json"
    path.write_text(json.dumps(world_data))
    with pytest.raises(SchemaVersionError, match="newer"):
        load_world(path)


def test_save_from_another_world_version_is_refused(world, state, tmp_path):
    path = tmp_path / "state.json"
    state.world_version = world.world_version + 1
    save_state(state, path)
    with pytest.raises(WorldMismatchError):
        load_state(path, world)


def test_exported_schemas_match_committed_files():
    """Fails when a model changed but `python scripts/export_schemas.py` was not re-run."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("export_schemas", ROOT / "scripts" / "export_schemas.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for filename, expected in module.render().items():
        committed = (ROOT / "schemas" / filename).read_text(encoding="utf-8")
        assert committed == expected, f"schemas/{filename} is stale; run scripts/export_schemas.py"


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda s: s.player.inventory.append("potion"),
        lambda s: setattr(s.player, "equipped", "sword"),
        lambda s: s.entities.pop("goblin"),
    ],
    ids=["unknown-item", "equipped-not-carried", "missing-entity"],
)
def test_save_that_disagrees_with_world_is_refused(world, state, tmp_path, corrupt):
    corrupt(state)
    path = tmp_path / "state.json"
    save_state(state, path)
    with pytest.raises(WorldMismatchError):
        load_state(path, world)
