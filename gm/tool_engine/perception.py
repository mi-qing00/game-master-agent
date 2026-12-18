"""What the player's character can see and remembers.

The engine knows the whole world. The model is only told what the character
knows, because a language model cannot be trusted to keep a secret it has
been given. Three rules:

- Sight: the player sees every entity reachable by line of travel from where
  they stand, ignoring other actors. Closed gates block sight; open ones do not.
- Memory: anything seen once is added to `player.known` and stays there.
- Reference: the player can only name (move to, attack, talk to) known entities.
"""

from collections import deque

from gm.core.grid import Grid, neighbours
from gm.models import PLAYER, Condition, GameState, GateState, Pos, World


def sight_tiles(world: World, state: GameState) -> set[Pos]:
    grid = Grid(world)
    closed_gates = {e.pos for e in state.entities.values() if isinstance(e, GateState) and not e.open}
    start = state.player.pos
    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nxt in neighbours(current):
            if nxt in seen or not grid.is_floor(nxt) or nxt in closed_gates:
                continue
            seen.add(nxt)
            queue.append(nxt)
    return seen


def visible_entities(world: World, state: GameState) -> set[str]:
    tiles = sight_tiles(world, state)
    visible = set()
    for name, entity in state.entities.items():
        # A closed gate never stands on a seen tile, but its face is visible from next to it.
        on_seen_tile = entity.pos in tiles
        gate_face_seen = isinstance(entity, GateState) and any(n in tiles for n in neighbours(entity.pos))
        if on_seen_tile or gate_face_seen:
            visible.add(name)
    return visible


def refresh_knowledge(world: World, state: GameState) -> list[str]:
    """Add newly visible entities to player.known (in world order). Returns the new names."""
    visible = visible_entities(world, state)
    new = [name for name in world.entities if name in visible and name not in state.player.known]
    state.player.known.extend(new)
    for name in new:
        state.player.heard_of.pop(name, None)  # seen now: no longer only a rumour
    return new


def can_reference(state: GameState, actor: str, name: str) -> bool:
    """Monsters know where the player is; the player only knows what they have seen."""
    return actor != PLAYER or name in state.player.known


def monster_condition(hp: int, max_hp: int) -> Condition:
    if hp <= 0:
        return Condition.DEFEATED
    if hp >= max_hp:
        return Condition.UNHURT
    if hp * 2 > max_hp:
        return Condition.WOUNDED
    return Condition.BADLY_WOUNDED
