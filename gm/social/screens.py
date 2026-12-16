"""What the player reads outside the story: the scene after the intro and on /look, and the /state card.
Built from world data only; no model is involved."""


from gm.core.grid import adjacent as tiles_adjacent
from gm.models.social import SocialState, SocialWorld
from gm.social.grid import area_of
from gm.social.prompts.views import attitude_words


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _fixture_name(world: SocialWorld, fixture: str) -> str:
    return world.fixtures[fixture].name or "the " + fixture.replace("_", " ")


def _nearest_fixture(world: SocialWorld, state: SocialState, who: str) -> str:
    """The closest fixture in the same room, if within rules.near_tiles; else ""."""
    within = world.rules.near_tiles
    pos, room = state.characters[who].pos, area_of(world, state, who)
    near = [(max(abs(pos[0] - f.pos[0]), abs(pos[1] - f.pos[1])), name) for name, f in world.fixtures.items()
            if world.area_of(f.pos) == room]
    distance, fixture = min(near) if near else (within + 1, "")
    return _fixture_name(world, fixture) if distance <= within else ""


def whereabouts(world: SocialWorld, state: SocialState, who: str, viewer: str) -> str:
    """Where someone is, in words, from the viewer's side of the room (positions, never coordinates)."""
    pos, mine = state.characters[who].pos, state.characters[viewer].pos
    if tiles_adjacent(pos, mine):  # the same adjacency give and use require
        return "right beside you"
    fixture = _nearest_fixture(world, state, who)
    return f"by {fixture}" if fixture else f"across the {area_of(world, state, who)}"


def scene_text(world: SocialWorld, state: SocialState, viewer: str) -> str:
    """The surroundings and the people in sight, from data and the current state (D26). No model call, so
    it can never invent or reveal anything."""
    room = area_of(world, state, viewer)
    nearest = _nearest_fixture(world, state, viewer)
    parts = [f"You are in the {room}" + (f", by {nearest}." if nearest else ".")]
    if world.areas[room].description:
        parts.append(world.areas[room].description)
    shut = [f"{_cap(_fixture_name(world, f))}: {s}." for f, s in state.fixtures.items()
            if s and world.area_of(world.fixtures[f].pos) == room]
    parts += shut
    lines = [" ".join(parts), ""]
    here = [c for c, s in state.characters.items() if c != viewer and s.alive and area_of(world, state, c) == room]
    if here:
        lines.append("In sight:")
        for who in here:
            d = world.characters[who]
            looks = d.card.appearance if d.card else d.inspect
            lines.append(f"- {_cap(d.name)}, {whereabouts(world, state, who, viewer)}. {looks}")
    elsewhere = {}
    for who, s in state.characters.items():
        if who != viewer and s.alive and area_of(world, state, who) not in (room, None):
            elsewhere.setdefault(area_of(world, state, who), []).append(world.characters[who].name)
    for other, names in elsewhere.items():
        lines.append(f"Through the doorway, in the {other}: {', '.join(names)}.")
    return "\n".join(lines).strip()


def current_objective(world: SocialWorld, state: SocialState) -> str:
    """The last objective whose facts the player holds (first-hand if `sure`), else the world's goal."""
    me = state.characters[world.player_id]
    text = world.goal
    for objective in world.objectives:
        beliefs = [me.beliefs.get(f) for f in objective.knows]
        if all(b is not None and b.stance == "believed" and (b.strong or not objective.sure) for b in beliefs):
            text = objective.text
    return text


def player_card(world: SocialWorld, state: SocialState, round_number: int) -> str:
    """/state: who she is, what she carries, her one stat, her objective, how people seem, her notes."""
    player = world.player_id
    d = world.characters[player]
    clock = world.clock[round_number - 1] if 0 < round_number <= len(world.clock) else ""
    held = [i for i, h in state.holders.items() if h == player]
    sign = "+" if d.charisma >= 0 else "-"
    lines = [f"{d.name}: {d.inspect}",
             f"Round {round_number} of {world.rules.max_turns}. {clock}".rstrip(),
             f"Charisma {sign}{abs(d.charisma)} (added to your persuasion rolls).",
             "You carry:" if held else "You carry nothing.",
             *[f"  - {i.replace('_', ' ')}: {world.items[i].description}" for i in held],
             f"Objective: {current_objective(world, state)}",
             "How people seem toward you:",
             *[f"  - {name}: {feeling}" for name, feeling in attitude_words(world, state).items()]]
    if state.journal:
        lines += ["Your notes:", *[f"  - {j.text}" for j in state.journal[-5:]]]
    return "\n".join(lines)
