"""Schema for state.json: everything that can change during play, and nothing else."""

from typing import Annotated, Literal, Union

from pydantic import Field

from gm.models.base import Pos, StrictModel
from gm.models.enums import EntityKind, Mode


class PlayerState(StrictModel):
    pos: Pos
    hp: int = Field(ge=0)
    max_hp: int = Field(gt=0)
    base_attack: int = Field(ge=0)
    inventory: list[str] = Field(default_factory=list)
    equipped: str | None = None
    known: list[str] = Field(
        default_factory=list,
        description="Entities the player has seen. Only these are shown to the model or can be targeted.",
    )


class JournalEntry(StrictModel):
    """One line of the player's journal, written by the engine, never by the model."""

    turn: int
    text: str


class MemoryEntry(StrictModel):
    """One thing an NPC perceived or said, from the NPC's own point of view."""

    turn: int
    kind: Literal["saw", "heard", "said"]
    text: str


class NpcState(StrictModel):
    kind: Literal[EntityKind.NPC]
    pos: Pos
    stock: list[str] = Field(default_factory=list)
    memory: list[MemoryEntry] = Field(default_factory=list)
    told: list[str] = Field(default_factory=list, description="Ids of facts this NPC has already shared.")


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
    mode: Mode = Mode.EXPLORATION
    talking_to: str | None = Field(
        default=None, description="The NPC the player is in conversation with. Set by talking, cleared by leaving."
    )
    player: PlayerState
    entities: dict[str, EntityState]
    journal: list[JournalEntry] = Field(default_factory=list)
