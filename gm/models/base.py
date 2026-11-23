from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = 1
"""Current version for world.json, state.json and events.jsonl."""

Pos = tuple[int, int]
"""A tile position as (x, y), with (0, 0) at the top left of the map."""


class StrictModel(BaseModel):
    """Base for every schema: unknown fields are an error, not ignored."""

    model_config = ConfigDict(extra="forbid")
