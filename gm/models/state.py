"""Schema for state.json: everything that can change during play, and nothing else."""

from typing import Annotated, Literal, Union

from pydantic import Field

from gm.models.base import Pos, StrictModel
from gm.models.enums import EntityKind


class PlayerState(StrictModel):
    pos: Pos
    hp: int = Field(ge=0)
    max_hp: int = Field(gt=0)
    base_attack: int = Field(ge=0)
    inventory: list[str] = Field(default_factory=list)
    equipped: str | None = None


class NpcState(StrictModel):
    kind: Literal[EntityKind.NPC]
    pos: Pos
    stock: list[str] = Field(default_factory=list)


class GateState(StrictModel):
    kind: Literal[EntityKind.GATE]
    pos: Pos
    open: bool


class MonsterState(StrictModel):
    kind: Literal[EntityKind.MONSTER]
    pos: Pos
    hp: int = Field(ge=0)


EntityState = Annotated[Union[NpcState, GateState, MonsterState], Field(discriminator="kind")]


class GameState(StrictModel):
    schema_version: int
    world_id: str
    world_version: int
    session_id: str
    turn: int = Field(ge=0, description="Number of legal player actions so far.")
    player: PlayerState
    entities: dict[str, EntityState]
