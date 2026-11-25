"""Schema for world.json: static content that never changes during play."""

from typing import Annotated, Literal, Union

from pydantic import Field, model_validator

from gm.models.base import Pos, StrictModel
from gm.models.enums import Behavior, EntityKind, ItemEffectType, Terrain

# ---------------------------------------------------------------- items


class TradeEffect(StrictModel):
    """The item is currency: give it to an NPC who sells something for it."""

    type: Literal[ItemEffectType.TRADE]


class EquipEffect(StrictModel):
    """The item can be equipped and adds to the holder's attack."""

    type: Literal[ItemEffectType.EQUIP]
    attack_bonus: int = Field(ge=0)


ItemEffect = Annotated[Union[TradeEffect, EquipEffect], Field(discriminator="type")]


class ItemDef(StrictModel):
    effect: ItemEffect
    description: str = ""


# ---------------------------------------------------------------- conditions


class When(StrictModel):
    """A condition on the game state. Every field that is set must hold.

    Used to decide which NPC facts and which atmosphere hints are true right
    now, so authored text never contradicts the state.
    """

    player_has_item: str | None = None
    player_lacks_item: str | None = None
    npc_has_stock: str | None = Field(default=None, description="Only for NPC facts: this NPC still sells the item.")
    entity_alive: str | None = None
    entity_defeated: str | None = None
    gate_open: str | None = None
    gate_closed: str | None = None
    player_knows: str | None = None


class NpcFact(StrictModel):
    """One thing an NPC knows. It is only given to the NPC's voice when the player
    asks about its topic (or, for topic "greeting", on first meeting), and only
    while `when` holds. Unasked facts stay hidden."""

    id: str
    topic: str = Field(description='What the player must ask about to unlock it; "greeting" = first meeting.')
    text: str = Field(description="Something the NPC knows or feels, true while `when` holds.")
    when: When = Field(default_factory=When)


class Hint(StrictModel):
    """Atmosphere the narrator may use, for example a sound behind a closed gate."""

    zone: str | None = Field(default=None, description="Only shown when the player is in this zone.")
    text: str
    when: When = Field(default_factory=When)


# ---------------------------------------------------------------- entities


class NpcDef(StrictModel):
    kind: Literal[EntityKind.NPC]
    pos: Pos
    display_name: str = Field(description="Name the NPC is known by once met, e.g. Odo.")
    appearance: str = Field(default="", description="What anyone can see. Given to the narrator.")
    persona: str = Field(description="How the NPC talks and what they care about. Given only to the NPC's voice.")
    facts: list[NpcFact] = Field(default_factory=list)
    topics: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Topic -> a short hint of what it covers, shown only to the planner so it can match a question to "
            "a topic. A peek, never the content: it must not give away any fact."
        ),
    )
    sells: dict[str, str] = Field(
        default_factory=dict,
        description="Item sold -> item accepted as payment.",
    )


class GateDef(StrictModel):
    kind: Literal[EntityKind.GATE]
    pos: Pos
    open: bool = False
    appearance: str = ""


class MonsterDef(StrictModel):
    kind: Literal[EntityKind.MONSTER]
    pos: Pos
    hp: int = Field(gt=0)
    max_hp: int = Field(gt=0)
    attack: int = Field(ge=0)
    speed: int = Field(gt=0)
    behavior: Behavior
    home_zone: str
    appearance: str = ""


EntityDef = Annotated[Union[NpcDef, GateDef, MonsterDef], Field(discriminator="kind")]

# ---------------------------------------------------------------- world


class Zone(StrictModel):
    x: tuple[int, int] = Field(description="Inclusive range of columns in this zone.")


class Rules(StrictModel):
    hit_die: int = Field(default=20, gt=1)
    player_hits_on: int = Field(description="Minimum roll for the player to hit.")
    monster_hits_on: int = Field(description="Minimum roll for a monster to hit.")


class PlayerStart(StrictModel):
    pos: Pos
    hp: int = Field(gt=0)
    max_hp: int = Field(gt=0)
    base_attack: int = Field(ge=0)
    speed: int = Field(gt=0)
    inventory: list[str] = Field(default_factory=list)


class World(StrictModel):
    schema_version: int
    world_id: str
    world_version: int
    map: list[str] = Field(min_length=1)
    legend: dict[str, Terrain]
    zones: dict[str, Zone]
    rules: Rules
    player_start: PlayerStart
    items: dict[str, ItemDef]
    entities: dict[str, EntityDef]
    hints: list[Hint] = Field(default_factory=list)
    lore: list[str] = Field(
        default_factory=list,
        description="Public background the narrator may use. Never put secrets here: the narrator can reveal it.",
    )

    # Cross-field checks. Each error names the exact field that is wrong.
    @model_validator(mode="after")
    def _check_references(self) -> "World":
        width = len(self.map[0])
        for row_index, row in enumerate(self.map):
            if len(row) != width:
                raise ValueError(f"map row {row_index} has length {len(row)}, expected {width}")
            for char in row:
                if char not in self.legend:
                    raise ValueError(f"map character {char!r} is missing from legend")

        def is_floor(pos: Pos) -> bool:
            x, y = pos
            inside = 0 <= y < len(self.map) and 0 <= x < width
            return inside and self.legend[self.map[y][x]] == Terrain.FLOOR

        for name, zone in self.zones.items():
            low, high = zone.x
            if not 0 <= low <= high < width:
                raise ValueError(f"zone {name!r} columns {zone.x} are outside the map")

        for name, entity in self.entities.items():
            if isinstance(entity, NpcDef):
                used = {f.topic for f in entity.facts if f.topic != "greeting"}
                missing = sorted(used - set(entity.topics))
                if missing:
                    raise ValueError(f"{name}: topics {missing} need a description in 'topics'")
                unused = sorted(set(entity.topics) - used)
                if unused:
                    raise ValueError(f"{name}: topics {unused} are described but no fact uses them")

        if not is_floor(self.player_start.pos):
            raise ValueError("player_start.pos is not a floor tile")
        for item in self.player_start.inventory:
            if item not in self.items:
                raise ValueError(f"player_start.inventory names unknown item {item!r}")

        taken: dict[Pos, str] = {}
        for name, entity in self.entities.items():
            if name == "player":
                raise ValueError("'player' is reserved and cannot be an entity name")
            if not is_floor(entity.pos):
                raise ValueError(f"entities.{name}.pos is not a floor tile")
            if entity.pos in taken or entity.pos == self.player_start.pos:
                raise ValueError(f"entities.{name}.pos overlaps another actor")
            taken[entity.pos] = name
            if isinstance(entity, NpcDef):
                for sold, price in entity.sells.items():
                    if sold not in self.items or price not in self.items:
                        raise ValueError(f"entities.{name}.sells names an unknown item")
            if isinstance(entity, NpcDef):
                ids = [fact.id for fact in entity.facts]
                if len(ids) != len(set(ids)):
                    raise ValueError(f"entities.{name}.facts have duplicate ids")
                for number, fact in enumerate(entity.facts):
                    self._check_when(fact.when, f"entities.{name}.facts[{number}].when")
            if isinstance(entity, MonsterDef):
                if entity.home_zone not in self.zones:
                    raise ValueError(f"entities.{name}.home_zone {entity.home_zone!r} is not a zone")
                if entity.hp > entity.max_hp:
                    raise ValueError(f"entities.{name}.hp is above max_hp")
        for number, hint in enumerate(self.hints):
            if hint.zone is not None and hint.zone not in self.zones:
                raise ValueError(f"hints[{number}].zone {hint.zone!r} is not a zone")
            self._check_when(hint.when, f"hints[{number}].when")
        return self

    def _check_when(self, when: "When", where: str) -> None:
        for field_name in ("player_has_item", "player_lacks_item", "npc_has_stock"):
            value = getattr(when, field_name)
            if value is not None and value not in self.items:
                raise ValueError(f"{where}.{field_name} names unknown item {value!r}")
        for field_name in ("entity_alive", "entity_defeated", "gate_open", "gate_closed", "player_knows"):
            value = getattr(when, field_name)
            if value is not None and value not in self.entities:
                raise ValueError(f"{where}.{field_name} names unknown entity {value!r}")

    def topics_of(self, npc: str) -> list[str]:
        """Topics the player can ask this NPC about (shown to the planner, never the facts)."""
        definition = self.entities[npc]
        assert isinstance(definition, NpcDef)
        return list(dict.fromkeys(f.topic for f in definition.facts if f.topic != "greeting"))

    def topic_hints(self, npc: str) -> dict[str, str]:
        """Topic -> its short description, for the planner only."""
        definition = self.entities[npc]
        assert isinstance(definition, NpcDef)
        return {topic: definition.topics.get(topic, "") for topic in self.topics_of(npc)}

    def display_name(self, name: str) -> str:
        definition = self.entities.get(name)
        return definition.display_name if isinstance(definition, NpcDef) else name

    @property
    def width(self) -> int:
        return len(self.map[0])

    @property
    def height(self) -> int:
        return len(self.map)
