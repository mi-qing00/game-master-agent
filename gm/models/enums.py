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
    GAME_OVER = "game_over"
    DECLINED = "declined"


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


class Mode(StrEnum):
    """Which rules of play apply right now. The engine decides; the agent obeys."""

    EXPLORATION = "exploration"  # up to 3 tool calls per player message
    COMBAT = "combat"            # one action per player message, so every round is the player's choice
    ENDED = "ended"              # victory or defeat: epilogue, then the session ends


class DialogueAct(StrEnum):
    """What the player is doing in a conversation. The planner picks one; the world data decides
    which facts each act unlocks, so the planner never has to guess the designer's labels."""

    GREET = "greet"                # starting to talk, introductions
    CHAT = "chat"                  # small talk, remarks, anything without a request
    ASK_ABOUT = "ask_about"        # a question about something (needs "about")
    ASK_FOR_HELP = "ask_for_help"  # what should I do, any advice, where next
    ASK_FOR = "ask_for"            # wanting something the person has (needs "about")
    BARGAIN = "bargain"            # haggling, asking a price, offering a deal
    THREATEN = "threaten"          # threats and intimidation
    FAREWELL = "farewell"          # leaving the conversation


class NoticeKind(StrEnum):
    """Categories of player-facing system messages, shown apart from the narration."""

    REFUSAL = "refusal"
    DISCOVERY = "discovery"
    ITEM = "item"
    COMBAT = "combat"
    WORLD = "world"
    MODE = "mode"
    TIP = "tip"


class DeclineReason(StrEnum):
    """Why the model refused a request that no tool covers."""

    IMPOSSIBLE = "impossible"      # the rules do not allow it (raise my attack to 100)
    NOT_IN_WORLD = "not_in_world"  # the thing does not exist here (a power potion)
    UNCLEAR = "unclear"            # the game master cannot tell what the player wants


class Condition(StrEnum):
    """How hurt a monster looks. Monster HP numbers are hidden, as in tabletop play."""

    UNHURT = "unhurt"
    WOUNDED = "wounded"
    BADLY_WOUNDED = "badly wounded"
    DEFEATED = "defeated"


class HpTag(StrEnum):
    HEALTHY = "Healthy"
    BLOODIED = "Bloodied"
    DEFEATED = "Defeated"


PLAYER = "player"
"""Actor name used for the player in tool calls and event logs."""

DECLINE = "decline"
"""Pseudo-action the model uses to refuse a request no tool covers. Handled by the engine, not a tool."""

DIRECTION_DELTAS: dict[Direction, tuple[int, int]] = {
    Direction.NORTH: (0, -1),
    Direction.SOUTH: (0, 1),
    Direction.EAST: (1, 0),
    Direction.WEST: (-1, 0),
}
