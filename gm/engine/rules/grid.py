"""Grid geometry for social worlds. Walls and fixtures block a path; people can be walked past but not stood on
(D40: three guests in a corner of a small hall must not wall someone in)."""

from collections import deque

from gm.core.geometry import neighbours
from gm.core.schema import Pos
from gm.engine.models.world import SocialState, SocialWorld


def position(world: SocialWorld, state: SocialState, name: str) -> Pos | None:
    """Where a character or fixture is; an item is where its holder is."""
    if name in state.characters:
        return state.characters[name].pos
    if name in world.fixtures:
        return world.fixtures[name].pos
    if name in state.holders:
        return position(world, state, state.holders[name])  # a character, or a fixture the item lies at
    return None


def next_to(world: SocialWorld, a: Pos, b: Pos) -> bool:
    """One step apart, diagonals included (D41): in a crowded room you can reach past a shoulder, so two
    people beside someone at a wall no longer shut everyone else out. Not across a wall corner, where both
    tiles between the two are wall. Walking still goes by the four straight steps."""
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    if max(dx, dy) != 1:
        return False
    return dx + dy == 1 or world.is_floor((a[0], b[1])) or world.is_floor((b[0], a[1]))


def around(world: SocialWorld, pos: Pos) -> set[Pos]:
    """The floor tiles next to a position, diagonals included."""
    x, y = pos
    tiles = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy}
    return {t for t in tiles if world.is_floor(t) and next_to(world, pos, t)}


def area_of(world: SocialWorld, state: SocialState, name: str) -> str | None:
    if name in world.fixtures:
        return world.room_of_fixture(name)
    if name in state.holders and state.holders[name] in world.fixtures:
        return world.room_of_fixture(state.holders[name])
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
    """Breadth-first path to the nearest free goal tile, excluding the start. [] if already there. The path may
    pass people (one squeezes by) but never furniture or walls, and never ends on someone."""
    start = state.characters[mover].pos
    if start in goals:
        return []
    furniture = {f.pos for f in world.fixtures.values()}
    people = blocked(world, state, mover) - furniture
    came: dict[Pos, Pos | None] = {start: None}
    queue = deque([start])
    while queue:
        here = queue.popleft()
        for nxt in neighbours(here):
            if nxt in came or not world.is_floor(nxt) or nxt in furniture:
                continue
            came[nxt] = here
            if nxt in goals and nxt not in people:
                path = [nxt]
                while came[path[-1]] != start:
                    path.append(came[path[-1]])  # type: ignore[arg-type]
                return list(reversed(path))
            queue.append(nxt)
    return None


def goals_for(world: SocialWorld, state: SocialState, mover: str, place: str) -> set[Pos]:
    """Tiles that count as having reached a place: next to a character or fixture, inside an area. A place
    is always on the map: there is no "home" (D40)."""
    if place in world.areas:
        area = world.areas[place]
        return {(x, y) for x in range(area.x[0], area.x[1] + 1) for y in range(area.y[0], area.y[1] + 1)
                if world.is_floor((x, y))}
    target = position(world, state, place)
    if target is None:
        return set()
    # D49: walking up to someone ends in their room when it can. A doorway tile belongs to one room, so a walk
    # that stopped there, next to the girl but on the other side, left two people who could not talk.
    room = world.area_of(target)
    mine = state.characters[mover].pos
    if next_to(world, mine, target) and world.area_of(mine) == room:
        return {mine}
    beside = around(world, target)
    inside = {t for t in beside if world.area_of(t) == room}
    return inside or ({mine} if next_to(world, mine, target) else beside)


# ====================================================================== where someone is, in words


def fixture_name(world: SocialWorld, fixture: str) -> str:
    return world.fixtures[fixture].name or "the " + fixture.replace("_", " ")


def nearest_fixture(world: SocialWorld, state: SocialState, who: str) -> str:
    """The closest fixture in the same room, if within rules.near_tiles; else ""."""
    within = world.rules.near_tiles
    pos, room = state.characters[who].pos, area_of(world, state, who)
    near = [(max(abs(pos[0] - f.pos[0]), abs(pos[1] - f.pos[1])), name) for name, f in world.fixtures.items()
            if world.room_of_fixture(name) == room]
    distance, fixture = min(near) if near else (within + 1, "")
    return fixture_name(world, fixture) if distance <= within else ""


def whereabouts(world: SocialWorld, state: SocialState, who: str, viewer: str) -> str:
    """Where someone is, in words, from the viewer's side of the room (positions, never coordinates)."""
    pos, mine = state.characters[who].pos, state.characters[viewer].pos
    if next_to(world, pos, mine):  # the same adjacency give and use require
        return "right beside you"
    fixture = nearest_fixture(world, state, who)
    return f"by {fixture}" if fixture else f"across the {area_of(world, state, who)}"
