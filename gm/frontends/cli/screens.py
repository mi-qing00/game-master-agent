"""What the player reads outside the story: the scene after the intro and on /look, and the /state card.
Built from world data only; no model is involved."""


from gm.engine.models.world import SocialState, SocialWorld
from gm.engine.prompts.views import attitude_words, layout
from gm.engine.rules.grid import area_of, fixture_name, nearest_fixture, people_in, whereabouts


def name_styles(world: SocialWorld) -> dict[str, str | None]:
    """Each character's proper name and its color, for the terminal (gm.frontends.cli.terminal.set_names)."""
    return {d.proper_name: d.color for d in world.characters.values()}


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def scene_text(world: SocialWorld, state: SocialState, viewer: str) -> str:
    """The surroundings and the people in sight, from data and the current state (D26). No model call, so
    it can never invent or reveal anything."""
    room = area_of(world, state, viewer)
    nearest = nearest_fixture(world, state, viewer)
    parts = [f"You are in the {room}" + (f", by {nearest}." if nearest else ".")]
    if world.areas[room].description:
        parts.append(world.areas[room].description)
    shut = [f"{_cap(fixture_name(world, f))}: {s}." for f, s in state.fixtures.items()
            if s and world.room_of_fixture(f) == room]
    parts += shut
    around = layout(world, state, viewer)
    lines = [" ".join(parts), ""]
    if around:
        lines += ["Around you:", *[f"- {_cap(entry)}." for entry in around], ""]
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
