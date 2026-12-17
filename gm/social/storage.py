"""The Blood Moon Inn's files: load a social world, open or create a save, read its events (D2)."""

from pathlib import Path

from gm.core.storage import SessionFiles, WorldMismatchError, read_json, save_state
from gm.models.social import SOCIAL_SCHEMA_VERSION, SocialEvent, SocialState, SocialWorld
from gm.social.engine import new_social_state


def load_social_world(path: Path) -> SocialWorld:
    """A world file with "format": "social" (the Blood Moon Inn)."""
    return SocialWorld.model_validate(read_json(path))


def is_social(path: Path) -> bool:
    return read_json(path).get("format") == "social"


def open_social(files: SessionFiles, world: SocialWorld) -> tuple[SocialState, bool]:
    """Returns (state, resumed) for a social world, creating and saving a new game if none exists."""
    if files.state_path.exists():
        data = read_json(files.state_path)
        saved = data.get("schema_version", 1)
        if saved != SOCIAL_SCHEMA_VERSION:
            # An old save holds channels the engine no longer has (memory strings, carried turns): it cannot be
            # converted honestly, so it is refused by name rather than failing deep inside validation.
            raise WorldMismatchError(f"{files.state_path} was saved by an older engine (format {saved}, now "
                                     f"{SOCIAL_SCHEMA_VERSION}); start this session again with --new")
        state = SocialState.model_validate(data)
        if (state.world_id, state.world_version) != (world.world_id, world.world_version):
            raise WorldMismatchError(f"{files.state_path} was saved for {state.world_id} v{state.world_version}")
        return state, True
    state = new_social_state(world, files.session_id)
    save_state(state, files.state_path)
    return state, False


def read_social_events(path: Path) -> list[SocialEvent]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [SocialEvent.model_validate_json(line) for line in f if line.strip()]
