"""Schema for world.json: static content that never changes during play."""

from typing import Annotated, Literal, Union

from pydantic import Field, model_validator

from gm.models.base import Pos, StrictModel
from gm.models.enums import Behavior, DialogueAct, EntityKind, ItemEffectType, Terrain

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
    npc_told: str | None = Field(
        default=None, description="Only for NPC facts: this NPC has already told the player the fact with this id.")


class NpcFact(StrictModel):
    """One thing an NPC knows. It is only given to the NPC's voice when the player does one of
    its dialogue `acts` (greet facts also come on first meeting), about one of its `about`
    words when it has any, and only while `when` holds. Unasked facts stay hidden.

    The engine decides which facts fit; the planner only names the act and the subject."""

    id: str
    acts: list[DialogueAct] = Field(min_length=1, description="The dialogue acts that unlock this fact.")
    about: list[str] = Field(
        default_factory=list,
        description="For ask_about / ask_for: words the player's subject must contain (e.g. goblin, raids). "
        "Ignored for other acts. Empty: any subject.",
    )
    reveals_price: str | None = Field(
        default=None, description="Once told, the player knows this item's price (shown in the planner's state)."
    )
    unlocks: list[str] = Field(
        default_factory=list,
        description="Fact ids this one leads to. Once it is told, they become things the NPC may bring up next, "
        "whatever the player's words, so a conversation can move on without the player guessing keywords.",
    )
    mentions: list[str] = Field(
        default_factory=list,
        description="Entities this fact tells the player about. Once told, the player has heard of them and where "
        "they are said to be, without having seen them.",
    )
    secret: bool = Field(
        default=False,
        description="Never brought up as a lead: told only when the player's dialogue act and subject match it "
        "and its `when` holds (use when.npc_told to require an earlier fact first).",
    )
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
    heard_of: list[str] = Field(
        default_factory=list, description="Entities the player knows of from the start (the intro names them).")


class LegacyCommand(StrictModel):
    """A goblin-world command declared in data (D1). Its single effect hands the call to a v5 tool, so the
    command list comes from the world file while the goblin rules play exactly as before."""

    name: str
    description: str
    params: dict[str, str] = Field(default_factory=dict, description="Parameter name -> what it accepts.")
    effects: list[dict[str, str]] = Field(min_length=1, max_length=1)

    @model_validator(mode="after")
    def _one_tool(self) -> "LegacyCommand":
        effect = self.effects[0]
        if effect.get("op") != "v5_tool" or not effect.get("tool"):
            raise ValueError(f"command {self.name}: the goblin world supports only a v5_tool effect")
        return self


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
    intro: str = Field(default="", description="Hand-written opening narration, shown once when a game starts.")
    goal: str = Field(default="", description="What the player is trying to do, shown at the start and on resume.")
    commands: dict[str, LegacyCommand] = Field(
        default_factory=dict, description="Commands as data. Empty: the v5 tool registry is used directly.")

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
                ids = [f.id for f in entity.facts]
                if len(set(ids)) != len(ids):
                    raise ValueError(f"{name}: fact ids must be unique")
                secret = {f.id for f in entity.facts if f.secret}
                for fact in entity.facts:
                    for target in fact.unlocks:
                        if target not in ids:
                            raise ValueError(f"{name}.{fact.id}: unlocks unknown fact {target!r}")
                        if target in secret:
                            raise ValueError(f"{name}.{fact.id}: unlocks secret fact {target!r}; secrets are "
                                             "only told when asked")
                    for mentioned in fact.mentions:
                        if mentioned not in self.entities:
                            raise ValueError(f"{name}.{fact.id}: mentions unknown entity {mentioned!r}")
                    if fact.when.npc_told is not None and fact.when.npc_told not in ids:
                        raise ValueError(f"{name}.{fact.id}: when.npc_told names unknown fact {fact.when.npc_told!r}")
                    if fact.reveals_price is not None and fact.reveals_price not in entity.sells:
                        raise ValueError(f"{name}.{fact.id}: reveals the price of {fact.reveals_price!r}, "
                                         "which it does not sell")

        for name in self.player_start.heard_of:
            if name not in self.entities:
                raise ValueError(f"player_start.heard_of names unknown entity {name!r}")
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

    def said_to_be_in(self, name: str) -> str:
        """The zone an entity is said to be in, for the player's "heard of" knowledge."""
        definition = self.entities[name]
        home = getattr(definition, "home_zone", None)
        if home:
            return home
        for zone_name, zone in self.zones.items():
            if zone.x[0] <= definition.pos[0] <= zone.x[1]:
                return zone_name
        return "somewhere nearby"

    def display_name(self, name: str) -> str:
        definition = self.entities.get(name)
        return definition.display_name if isinstance(definition, NpcDef) else name

    @property
    def width(self) -> int:
        return len(self.map[0])

    @property
    def height(self) -> int:
        return len(self.map)
