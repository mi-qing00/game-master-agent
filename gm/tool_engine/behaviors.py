"""How monsters decide what to do. One function per Behavior value.

A behavior only proposes, in the same {"action", "argument"} shape the model
uses. The engine then validates and applies it with the same tools and rules
as the player, so a monster can never do something the rules forbid.
"""

from collections.abc import Callable
from typing import Any

from gm.core.grid import Grid, adjacent
from gm.models import PLAYER, Behavior, GameState, MonsterDef, World

BehaviorFn = Callable[[World, GameState, str], dict[str, Any] | None]


def chase(world: World, state: GameState, name: str) -> dict[str, Any] | None:
    """Attack the player when adjacent; otherwise walk towards them while they
    are in this monster's home zone; otherwise wait."""
    me = state.entities[name]
    definition = world.entities[name]
    assert isinstance(definition, MonsterDef)
    if me.hp <= 0 or state.player.hp <= 0:  # type: ignore[union-attr]
        return None
    if adjacent(me.pos, state.player.pos):
        return {"action": "attack", "argument": {"target": PLAYER}}
    if Grid(world).zone_of(state.player.pos) == definition.home_zone:
        return {"action": "move", "argument": {"to": PLAYER}}
    return None


BEHAVIORS: dict[Behavior, BehaviorFn] = {
    Behavior.CHASE: chase,
}
