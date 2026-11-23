"""Every closed set of names in the game.

Anything the model, the engine, the API, or a JSON file can name lives here,
so a typo fails at validation time instead of silently doing nothing.
"""

from enum import StrEnum


class ActionName(StrEnum):
    """Actions an actor can take through the tool registry."""

    MOVE = "move"
    ATTACK = "attack"
    USE_ITEM = "use_item"
    INTERACT = "interact"


class ReasonCode(StrEnum):
    """Why the engine rejected a proposal. Tests and the GUI match on these."""

    MALFORMED_PROPOSAL = "malformed_proposal"
    UNKNOWN_ACTION = "unknown_action"
    UNKNOWN_TARGET = "unknown_target"
    GATE_CLOSED = "gate_closed"
    NO_PATH = "no_path"
    TILE_BLOCKED = "tile_blocked"
    TARGET_NOT_ADJACENT = "target_not_adjacent"
    TARGET_NOT_HOSTILE = "target_not_hostile"
    TARGET_DEFEATED = "target_defeated"
    NOT_INTERACTABLE = "not_interactable"
    ALREADY_OPEN = "already_open"
    ITEM_NOT_IN_INVENTORY = "item_not_in_inventory"
    INVALID_ITEM_TARGET = "invalid_item_target"
    ACTOR_DEFEATED = "actor_defeated"


class EntityKind(StrEnum):
    NPC = "npc"
    MONSTER = "monster"
    GATE = "gate"


class ItemEffectType(StrEnum):
    TRADE = "trade"
    EQUIP = "equip"


class Behavior(StrEnum):
    CHASE = "chase"


class Terrain(StrEnum):
    WALL = "wall"
    FLOOR = "floor"


class Direction(StrEnum):
    NORTH = "north"
    SOUTH = "south"
    EAST = "east"
    WEST = "west"


class HpTag(StrEnum):
    HEALTHY = "Healthy"
    BLOODIED = "Bloodied"
    DEFEATED = "Defeated"


PLAYER = "player"
"""Actor name used for the player in tool calls and event logs."""

DIRECTION_DELTAS: dict[Direction, tuple[int, int]] = {
    Direction.NORTH: (0, -1),
    Direction.SOUTH: (0, 1),
    Direction.EAST: (1, 0),
    Direction.WEST: (-1, 0),
}
