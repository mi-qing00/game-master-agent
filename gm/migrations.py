"""Upgrade saved files from older schema versions.

Each entry in MIGRATIONS turns a dict of version N into version N + 1.
When a schema change ships, bump SCHEMA_VERSION and add one function here,
so existing saves keep loading instead of breaking.
"""

from collections.abc import Callable
from typing import Any

from gm.models.base import SCHEMA_VERSION

Migration = Callable[[dict[str, Any]], dict[str, Any]]

MIGRATIONS: dict[int, Migration] = {
    # 1: _v1_to_v2,   <- example of how the first migration would be registered
}


class SchemaVersionError(ValueError):
    pass


def upgrade(data: dict[str, Any], label: str) -> dict[str, Any]:
    version = data.get("schema_version")
    if not isinstance(version, int):
        raise SchemaVersionError(f"{label}: missing or invalid schema_version")
    if version > SCHEMA_VERSION:
        raise SchemaVersionError(
            f"{label}: schema_version {version} is newer than this code supports ({SCHEMA_VERSION})"
        )
    while version < SCHEMA_VERSION:
        if version not in MIGRATIONS:
            raise SchemaVersionError(f"{label}: no migration from schema_version {version}")
        data = MIGRATIONS[version](data)
        version += 1
        data["schema_version"] = version
    return data
