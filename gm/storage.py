"""Files on disk. Every read and write goes through the Pydantic models.

saves/<session_id>/state.json    current truth, rewritten atomically after every step
saves/<session_id>/events.jsonl  append-only history, one line per player input
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from gm.migrations import upgrade
from gm.models import (
    SCHEMA_VERSION,
    Event,
    GameState,
    GateDef,
    GateState,
    MonsterDef,
    MonsterState,
    NpcDef,
    NpcState,
    PlayerState,
    World,
)
from gm.modes import compute_mode
from gm.perception import refresh_knowledge

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORLD = PROJECT_ROOT / "data" / "world.json"
WORLDS = {"goblin": DEFAULT_WORLD, "blood_moon": PROJECT_ROOT / "data" / "blood_moon.json"}
DEFAULT_SAVES = PROJECT_ROOT / "saves"


class WorldMismatchError(ValueError):
    pass


def _read_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_world(path: Path = DEFAULT_WORLD) -> World:
    data = upgrade(_read_json(path), str(path))
    return World.model_validate(data)


def new_state(world: World, session_id: str) -> GameState:
    """The starting state, built entirely from world.json."""
    start = world.player_start
    entities = {}
    for name, d in world.entities.items():
        if isinstance(d, NpcDef):
            entities[name] = NpcState(kind=d.kind, pos=d.pos, stock=list(d.sells))
        elif isinstance(d, GateDef):
            entities[name] = GateState(kind=d.kind, pos=d.pos, open=d.open)
        elif isinstance(d, MonsterDef):
            entities[name] = MonsterState(kind=d.kind, pos=d.pos, hp=d.hp)
    state = GameState(
        schema_version=SCHEMA_VERSION,
        world_id=world.world_id,
        world_version=world.world_version,
        session_id=session_id,
        turn=0,
        player=PlayerState(
            pos=start.pos,
            hp=start.hp,
            max_hp=start.max_hp,
            base_attack=start.base_attack,
            inventory=list(start.inventory),
            heard_of={name: world.said_to_be_in(name) for name in start.heard_of},
        ),
        entities=entities,
    )
    refresh_knowledge(world, state)
    state.mode = compute_mode(world, state)
    return state


def load_state(path: Path, world: World) -> GameState:
    data = upgrade(_read_json(path), str(path))
    state = GameState.model_validate(data)
    if (state.world_id, state.world_version) != (world.world_id, world.world_version):
        raise WorldMismatchError(
            f"{path} was saved for world {state.world_id} v{state.world_version}, "
            f"but the loaded world is {world.world_id} v{world.world_version}"
        )
    check_state_matches_world(state, world, str(path))
    return state


def check_state_matches_world(state: GameState, world: World, label: str = "state") -> None:
    """Catch hand-edited or corrupted saves that pass the schema but name things
    the world does not have (for example an unknown item in the inventory)."""
    problems = []
    if set(state.entities) != set(world.entities):
        problems.append(f"entities {sorted(state.entities)} do not match the world's {sorted(world.entities)}")
    for name, entity in state.entities.items():
        definition = world.entities.get(name)
        if definition is not None and definition.kind != entity.kind:
            problems.append(f"entities.{name} is a {entity.kind}, but the world says {definition.kind}")
    for name in state.player.known:
        if name not in world.entities:
            problems.append(f"player.known has unknown entity {name!r}")
    for item in state.player.inventory:
        if item not in world.items:
            problems.append(f"player.inventory has unknown item {item!r}")
    if state.player.equipped is not None and state.player.equipped not in state.player.inventory:
        problems.append(f"player.equipped {state.player.equipped!r} is not in the inventory")
    if problems:
        raise WorldMismatchError(f"{label}: " + "; ".join(problems))


def save_state(state: GameState, path: Path) -> None:
    """Write to a temporary file, flush it to disk, then rename over the old file.

    The rename is atomic, so a crash leaves either the old file or the new one,
    never a half-written one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".state-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(state.model_dump_json(indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def append_event(event: Event, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(event.model_dump_json() + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_events(path: Path) -> list[Event]:
    if not path.exists():
        return []
    events = []
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if line.strip():
                data = upgrade(json.loads(line), f"{path}:{number}")
                events.append(Event.model_validate(data))
    return events


class SessionFiles:
    """Paths for one session, and the open-or-create logic used at startup."""

    def __init__(self, session_id: str, saves_dir: Path = DEFAULT_SAVES) -> None:
        self.session_id = session_id
        self.folder = saves_dir / session_id
        self.state_path = self.folder / "state.json"
        self.events_path = self.folder / "events.jsonl"
        self.live_path = self.folder / "live.jsonl"

    def open(self, world: World) -> tuple[GameState, bool]:
        """Returns (state, resumed). Creates and saves a new game if none exists."""
        if self.state_path.exists():
            return load_state(self.state_path, world), True
        state = new_state(world, self.session_id)
        save_state(state, self.state_path)
        return state, False

    def save(self, state: GameState) -> None:
        save_state(state, self.state_path)

    def next_event_index(self) -> int:
        if not self.events_path.exists():
            return 0
        with open(self.events_path, encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())


# ====================================================================== social worlds (D2)


def load_social_world(path: Path):
    """A world file with "format": "social" (the Blood Moon Inn)."""
    from gm.models.social import SocialWorld

    return SocialWorld.model_validate(_read_json(path))


def is_social(path: Path) -> bool:
    return _read_json(path).get("format") == "social"


def open_social(files: "SessionFiles", world):
    """Returns (state, resumed) for a social world, creating and saving a new game if none exists."""
    from gm.models.social import SocialState
    from gm.social_engine import new_social_state

    if files.state_path.exists():
        state = SocialState.model_validate(_read_json(files.state_path))
        if (state.world_id, state.world_version) != (world.world_id, world.world_version):
            raise WorldMismatchError(f"{files.state_path} was saved for {state.world_id} v{state.world_version}")
        return state, True
    state = new_social_state(world, files.session_id)
    save_state(state, files.state_path)
    return state, False


def read_social_events(path: Path):
    from gm.models.social import SocialEvent

    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [SocialEvent.model_validate_json(line) for line in f if line.strip()]
