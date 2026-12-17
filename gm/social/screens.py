"""What the player reads outside the story: the scene after the intro and on /look, and the /state card.
Built from world data only; no model is involved."""


from gm.models.social import SocialState, SocialWorld
from gm.social.grid import area_of, next_to, people_in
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
            if world.room_of_fixture(name) == room]
    distance, fixture = min(near) if near else (within + 1, "")
    return _fixture_name(world, fixture) if distance <= within else ""


# Facing -> (forward, right) as map steps; y grows southward.
_FACING = {"north": ((0, -1), (1, 0)), "east": ((1, 0), (0, 1)), "south": ((0, 1), (-1, 0)),
           "west": ((-1, 0), (0, -1))}
_SIDES = ["ahead", "ahead and to your right", "to your right", "behind you to the right", "behind you",
          "behind you to the left", "to your left", "ahead and to your left"]


def direction(world: SocialWorld, origin: tuple[int, int], pos: tuple[int, int]) -> str:
    """Where `pos` lies from `origin`, in words relative to the world's facing (D40)."""
    import math

    (fx, fy), (rx, ry) = _FACING[world.rules.facing]
    dx, dy = pos[0] - origin[0], pos[1] - origin[1]
    ahead, right = dx * fx + dy * fy, dx * rx + dy * ry
    sector = round(math.degrees(math.atan2(right, ahead)) / 45) % 8
    return _SIDES[sector]


def _distance_words(origin: tuple[int, int], pos: tuple[int, int]) -> str:
    steps = max(abs(pos[0] - origin[0]), abs(pos[1] - origin[1]))
    return "right beside you" if steps <= 1 else "a few steps away" if steps <= 3 else "across the room"


def layout_text(world: SocialWorld, state: SocialState, viewer: str) -> str:
    """The room's layout from where the viewer stands, in left/right words, and the doorways to other rooms.
    Built from the map, so it is always true and needs no model (D40)."""
    here = state.characters[viewer].pos
    room = area_of(world, state, viewer)
    parts = [f"{direction(world, here, f.pos)}, {_fixture_name(world, name)}, {_distance_words(here, f.pos)}"
             for name, f in world.fixtures.items() if world.room_of_fixture(name) == room and f.pos != here]
    for other, area in world.areas.items():
        if other == room:
            continue
        tiles = [(x, y) for x in range(area.x[0], area.x[1] + 1) for y in range(area.y[0], area.y[1] + 1)
                 if world.is_floor((x, y))]
        door = [t for t in tiles if any(world.area_of(n) == room for n in
                                        ((t[0] + 1, t[1]), (t[0] - 1, t[1]), (t[0], t[1] + 1), (t[0], t[1] - 1)))]
        if door or tiles:
            nearest = min(door or tiles, key=lambda t: abs(t[0] - here[0]) + abs(t[1] - here[1]))
            parts.append(f"{direction(world, here, nearest)}, through a doorway, the {other}")
    return ("Around you: " + "; ".join(parts) + ".") if parts else ""


def whereabouts(world: SocialWorld, state: SocialState, who: str, viewer: str) -> str:
    """Where someone is, in words, from the viewer's side of the room (positions, never coordinates)."""
    pos, mine = state.characters[who].pos, state.characters[viewer].pos
    if next_to(world, pos, mine):  # the same adjacency give and use require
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
            if s and world.room_of_fixture(f) == room]
    parts += shut
    layout = layout_text(world, state, viewer)
    lines = [" ".join(parts), *([layout] if layout else []), ""]
    here = people_in(world, state, room, exclude=viewer)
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


def moon(world: SocialWorld, round_number: int) -> str:
    """The clock line for a round, from world data; "" past the end of the clock."""
    return world.clock[round_number - 1] if 0 < round_number <= len(world.clock) else ""


def round_title(world: SocialWorld, round_number: int) -> str:
    """The header over a round's story: "Round 4 of 10 · <moon line>" (design review D4)."""
    clock = moon(world, round_number)
    return f"Round {round_number} of {world.rules.max_turns}" + (f" · {clock}" if clock else "")


def how_to_play(world: SocialWorld) -> str:
    """The /help text. Built from world data, so another social world reads right without code changes."""
    return (f"Type what you do or say in plain words; each message is one round, and you have "
            f"{world.rules.max_turns}. Put words you say aloud in quotes and name who you say them to "
            '(for example: tell the hunter "I saw blood on his hand"). You may walk, speak and do one thing in '
            "the same message. Questions for the game master, and anything unclear, cost no round.\n"
            "Commands (never cost a round): /look the room and who is in sight, /state who you are and what "
            "you carry, /help this text, /quit leave (the game is saved after every round).")


def resume_recap(world: SocialWorld, state: SocialState, last_narration: str | None) -> str:
    """What a returning player needs (design review D4): where the night stands, what happened last, the aim."""
    parts = [f"Resumed after round {state.round} of {world.rules.max_turns}. {moon(world, state.round)}".strip()]
    if last_narration:
        parts.append("Last time:\n" + last_narration)
    parts.append(f"Objective: {current_objective(world, state)}")
    return "\n\n".join(parts)
