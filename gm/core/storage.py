"""Files on disk, shared by every world. Every read and write goes through a Pydantic model.

saves/<session_id>/state.json    current truth, rewritten atomically after every step
saves/<session_id>/events.jsonl  append-only history, one line per player input
saves/<session_id>/live.jsonl    the live system log
saves/<session_id>-archived-<UTC time>/  an earlier session, moved aside whole

Loading a world or a save belongs to the engine (social/storage.py).
"""

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORLDS = {"blood_moon": PROJECT_ROOT / "data" / "blood_moon.json"}
DEFAULT_WORLD = "blood_moon"
DEFAULT_SAVES = PROJECT_ROOT / "saves"


class WorldMismatchError(ValueError):
    pass


def read_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_state(state: BaseModel, path: Path) -> None:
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


def append_event(event: BaseModel, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(event.model_dump_json() + "\n")
        f.flush()
        os.fsync(f.fileno())


class SessionFiles:
    """Paths for one session; the engine opens it (social/storage.open_social)."""

    def __init__(self, session_id: str, saves_dir: Path = DEFAULT_SAVES) -> None:
        self.session_id = session_id
        self.folder = saves_dir / session_id
        self.state_path = self.folder / "state.json"
        self.events_path = self.folder / "events.jsonl"
        self.live_path = self.folder / "live.jsonl"

    def save(self, state: BaseModel) -> None:
        save_state(state, self.state_path)

    def next_event_index(self) -> int:
        if not self.events_path.exists():
            return 0
        with open(self.events_path, encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())

    def archive(self) -> Path | None:
        """Move the session's folder aside, unread, so any format can be archived. None if there is no folder.

        The archive sits beside the session, not in a shared archive folder: no session name can then collide with
        that folder or be moved into itself.
        """
        if not self.folder.exists():
            return None
        name = f"{self.folder.name}-archived-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
        target = self.folder.with_name(name)
        copy = 2
        while target.exists():
            target = self.folder.with_name(f"{name}-{copy}")
            copy += 1
        return self.folder.rename(target)
