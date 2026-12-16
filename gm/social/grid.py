"""Grid geometry for social worlds: fixtures and living characters block a tile; walls block too."""

from collections import deque

from gm.core.grid import adjacent, neighbours
from gm.models.base import Pos
from gm.models.social import HOME, SocialState, SocialWorld


def position(world: SocialWorld, state: SocialState, name: str) -> Pos | None:
    """Where a character or fixture is; an item is where its holder is."""
    if name in state.characters:
        return state.characters[name].pos
    if name in world.fixtures:
        return world.fixtures[name].pos
    if name in state.holders:
        return state.characters[state.holders[name]].pos
    return None


def area_of(world: SocialWorld, state: SocialState, name: str) -> str | None:
    pos = position(world, state, name)
    return world.area_of(pos) if pos is not None else None


def people_in(world: SocialWorld, state: SocialState, area: str | None, exclude: str | None = None) -> list[str]:
    """Living characters in an area, in world order, without `exclude` (usually the one looking)."""
    return [c for c, s in state.characters.items()
            if c != exclude and s.alive and area is not None and area_of(world, state, c) == area]


def blocked(world: SocialWorld, state: SocialState, mover: str) -> set[Pos]:
    tiles = {f.pos for f in world.fixtures.values()}
    tiles |= {c.pos for n, c in state.characters.items() if n != mover and c.alive}
    return tiles


def path_to(world: SocialWorld, state: SocialState, mover: str, goals: set[Pos]) -> list[Pos] | None:
    """Breadth-first path to the nearest goal tile, excluding the start. [] if already there."""
    start = state.characters[mover].pos
    if start in goals:
        return []
    walls = blocked(world, state, mover)
    came: dict[Pos, Pos | None] = {start: None}
    queue = deque([start])
    while queue:
        here = queue.popleft()
        for nxt in neighbours(here):
            if nxt in came or not world.is_floor(nxt) or nxt in walls:
                continue
            came[nxt] = here
            if nxt in goals:
                path = [nxt]
                while came[path[-1]] != start:
                    path.append(came[path[-1]])  # type: ignore[arg-type]
                return list(reversed(path))
            queue.append(nxt)
    return None


def goals_for(world: SocialWorld, state: SocialState, mover: str, place: str) -> set[Pos]:
    """Tiles that count as having reached a place: next to a character or fixture, inside an area."""
    if place == HOME:
        # Home is a place, not one tile: the start tile, or beside it while someone else stands there.
        start = world.characters[mover].pos
        if start == state.characters[mover].pos or start not in blocked(world, state, mover):
            return {start}
        return {n for n in neighbours(start) if world.is_floor(n)}
    if place in world.areas:
        area = world.areas[place]
        return {(x, y) for x in range(area.x[0], area.x[1] + 1) for y in range(area.y[0], area.y[1] + 1)
                if world.is_floor((x, y))}
    target = position(world, state, place)
    if target is None:
        return set()
    if adjacent(state.characters[mover].pos, target):
        return {state.characters[mover].pos}
    return {n for n in neighbours(target) if world.is_floor(n)}
