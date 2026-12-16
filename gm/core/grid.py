"""Tile geometry: what is walkable, who stands where, and shortest paths.

Movement is four-directional. A tile is blocked by a wall, a closed gate,
an NPC, a living monster, or the player. Defeated monsters do not block.
"""

from collections import deque

from gm.models import PLAYER, GameState, GateState, MonsterState, Pos, Terrain, World


def neighbours(pos: Pos) -> list[Pos]:
    x, y = pos
    return [(x, y - 1), (x, y + 1), (x + 1, y), (x - 1, y)]


def manhattan(a: Pos, b: Pos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def adjacent(a: Pos, b: Pos) -> bool:
    return manhattan(a, b) == 1


def compass(origin: Pos, target: Pos) -> str:
    """Rough direction from origin to target, e.g. 'north-east'."""
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    parts = []
    if dy < 0:
        parts.append("north")
    elif dy > 0:
        parts.append("south")
    if dx > 0:
        parts.append("east")
    elif dx < 0:
        parts.append("west")
    return "-".join(parts) or "here"


def actor_pos(state: GameState, actor: str) -> Pos:
    if actor == PLAYER:
        return state.player.pos
    return state.entities[actor].pos


class Grid:
    def __init__(self, world: World) -> None:
        self.world = world

    def is_floor(self, pos: Pos) -> bool:
        x, y = pos
        if not (0 <= y < self.world.height and 0 <= x < self.world.width):
            return False
        return self.world.legend[self.world.map[y][x]] == Terrain.FLOOR

    def zone_of(self, pos: Pos) -> str | None:
        for name, zone in self.world.zones.items():
            low, high = zone.x
            if low <= pos[0] <= high:
                return name
        return None

    def zone_tiles(self, zone: str) -> list[Pos]:
        low, high = self.world.zones[zone].x
        return [
            (x, y)
            for y in range(self.world.height)
            for x in range(low, high + 1)
            if self.is_floor((x, y))
        ]

    def occupied(self, state: GameState, actor: str, *, gates_open: bool = False) -> set[Pos]:
        """Tiles the given actor cannot enter, apart from walls."""
        blocked: set[Pos] = set()
        if actor != PLAYER:
            blocked.add(state.player.pos)
        for name, entity in state.entities.items():
            if name == actor:
                continue
            if isinstance(entity, GateState):
                if not entity.open and not gates_open:
                    blocked.add(entity.pos)
            elif isinstance(entity, MonsterState) and entity.hp <= 0:
                continue
            else:
                blocked.add(entity.pos)
        return blocked

    def closed_gate_at(self, state: GameState, pos: Pos) -> bool:
        return any(
            isinstance(e, GateState) and not e.open and e.pos == pos for e in state.entities.values()
        )

    def passable(self, pos: Pos, blocked: set[Pos], zone: str | None = None) -> bool:
        if not self.is_floor(pos) or pos in blocked:
            return False
        return zone is None or self.zone_of(pos) == zone

    def shortest_path(
        self,
        state: GameState,
        actor: str,
        goals: set[Pos],
        *,
        gates_open: bool = False,
        zone: str | None = None,
    ) -> list[Pos] | None:
        """Breadth-first search from the actor to the nearest goal tile.

        Returns the tiles to walk, excluding the start: [] if the actor is
        already on a goal, None if no goal is reachable.
        """
        start = actor_pos(state, actor)
        if start in goals:
            return []
        blocked = self.occupied(state, actor, gates_open=gates_open)
        came_from: dict[Pos, Pos | None] = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in neighbours(current):
                if nxt in came_from or not self.passable(nxt, blocked, zone):
                    continue
                came_from[nxt] = current
                if nxt in goals:
                    path = [nxt]
                    while came_from[path[-1]] != start:
                        path.append(came_from[path[-1]])  # type: ignore[arg-type]
                    return list(reversed(path))
                queue.append(nxt)
        return None

    def approach_tiles(self, state: GameState, actor: str, target: Pos, *, gates_open: bool = False) -> set[Pos]:
        """Free tiles next to target where the actor could stand."""
        blocked = self.occupied(state, actor, gates_open=gates_open)
        start = actor_pos(state, actor)
        return {
            n for n in neighbours(target) if self.is_floor(n) and (n not in blocked or n == start)
        }
