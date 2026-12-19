"""What each actor knows and sees: the building blocks every briefing shares (principle 5)."""

from typing import Any

from gm.engine.models.world import FactKind, SocialState, SocialWorld, Volume
from gm.engine.rules.commands import menu
from gm.engine.rules.grid import area_of, people_in, whereabouts
from gm.engine.rules.hearing import audience
from gm.engine.rules.round import Round, believes, label
from gm.engine.rules.speech import may_tell

MANNERS = ("calm: plain, neutral. friendly: warm, kind, polite, offering. evasive: dodging, vague, hiding something. "
           "threatening: menacing, intimidating, ordering with force. violent: hitting, grabbing, tying, attacking.")


def menu_docs(rnd: Round, actor: str, skip: str | None = None) -> str:
    lines = []
    for verb, command in menu(rnd, actor).items():
        if verb == skip:
            continue
        params = ", ".join(f"{name}: {kind.value}" for name, kind in command.params.items()) or "none"
        lines.append(f"- {verb}({params}): {command.description}")
    return "\n".join(lines)


def people(rnd: Round, viewer: str) -> list[dict[str, Any]]:
    world, state = rnd.world, rnd.state
    mine = area_of(world, state, viewer)
    rows = []
    for name, me in state.characters.items():
        if name == viewer:
            continue
        row: dict[str, Any] = {"id": name, "name": world.characters[name].name, "room": area_of(world, state, name)}
        if not me.alive:
            row["dead"] = True
        if row["room"] == mine:
            # D49: where they stand, in the words the player's screen uses. Without it the narrator placed people
            # by their card ("by the front door") after they had walked away.
            row["where"] = whereabouts(world, state, name, viewer)
            card = world.characters[name].card
            row["looks"] = card.appearance if card else world.characters[name].inspect
            row["holding"] = [seen_item(world, i) for i, h in state.holders.items()
                              if h == name and world.items[i].visible]
            names = {s.name for s in me.statuses}
            shown = [status_words(world, s.name) + (f" at {s.target}" if s.target else "")
                     for s in me.statuses if not (s.name == "detained" and "held_still" in names)
                     and not (s.name in world.rules.statuses and world.rules.statuses[s.name].hidden)]
            if shown:
                row["status"] = shown
        rows.append(row)
    return rows


def seen_item(world, item: str) -> str | dict[str, str]:
    """A visible item as others see it: its handle, with how it looks when the world says (never what it does)."""
    looks = world.items[item].seen_as
    return {"id": item, "looks": looks} if looks else item


def status_words(world, name: str) -> str:
    """How a status reads to others, from the world (D42); being made to stay put is not the same as being
    unable to dodge (D19), so a world says which is which."""
    look = world.rules.statuses.get(name)
    return look.words if look and look.words else name.replace("_", " ")


def held(rnd: Round, who: str) -> list[str]:
    return [i for i, h in rnd.state.holders.items() if h == who]


def facts_held(rnd: Round, who: str) -> list[dict[str, str]]:
    world = rnd.world
    rows = []
    for fact, belief in rnd.state.characters[who].beliefs.items():
        if belief.stance != "believed" or world.facts[fact].kind == FactKind.ACCUSATION:
            continue
        source = {"self": "you know it", "seen": "you saw it", "inspect": "you saw it",
                  "rule": "you worked it out"}.get(belief.source, f"told by {rnd.name(belief.source)}")
        rows.append({"id": fact, "text": world.facts[fact].text, "source": source})
    return rows


def people_here(rnd: Round, npc: str) -> list[str]:
    return people_in(rnd.world, rnd.state, area_of(rnd.world, rnd.state, npc), exclude=npc)


def guarded_view(rnd: Round, npc: str) -> dict[str, list[str]]:
    """For each guarded fact the NPC holds: the people here it would tell (D19).

    Saying a guarded fact in words while the engine drops it from the facts list would still leak it to the
    player, so the NPC is shown whom it may tell, and a reply that tells anyone else is sent back."""
    present = people_here(rnd, npc)
    guards = rnd.world.characters[npc].guarded
    return {f["id"]: may_tell(rnd, npc, f["id"], present) for f in facts_held(rnd, npc) if f["id"] in guards}


def kept_facts(rnd: Round, npc: str) -> list[str]:
    """Guarded facts the NPC can tell nobody here right now."""
    return [f for f, people in guarded_view(rnd, npc).items() if not people]


def voice_docs(world: SocialWorld) -> str:
    """How far each volume carries, as words, from the world's hearing rules (D45)."""
    out = []
    for volume, earshot in world.rules.hearing.items():
        steps = "the whole room" if earshot.tiles is None else f"within {earshot.tiles} step" + (
            "s" if earshot.tiles != 1 else "")
        who = f"only the people spoken to, {steps}" if earshot.addressed_only else f"anyone {steps}" \
            if earshot.tiles is not None else "everyone in the room"
        seen = "; watchful people further off see that you talk" if earshot.seen_by_watchful else ""
        afar = "; the other rooms hear that someone shouted" if earshot.other_rooms else ""
        out.append(f"{volume}: heard by {who}{seen}{afar}")
    return ". ".join(out) + "."


def in_earshot(rnd: Round, who: str) -> list[str]:
    """The people who would hear `who` speak at an ordinary voice from where it stands (D45)."""
    world, state = rnd.world, rnd.state
    heard = audience(world, state, who, Volume.TALK, [], everyone=True)
    return [p for p in heard.hearers if p != who]


def accusations(world: SocialWorld) -> list[dict[str, str]]:
    return [{"id": f, "text": d.text.replace(" (true)", "")} for f, d in world.facts.items()
            if d.kind == FactKind.ACCUSATION]


def handles(rnd: Round) -> dict[str, list[str]]:
    world = rnd.world
    return {"characters": list(world.characters), "fixtures": list(world.fixtures),
            "items": [i for i in world.items if i in rnd.state.holders], "rooms": list(world.areas)}


def attitude_words(world: SocialWorld, state: SocialState) -> dict[str, str]:
    """For /state: how each NPC seems toward the player, in words (never scores)."""
    player = world.player_id
    return {world.characters[n].name: label(world, state, n, player) for n in state.characters
            if n != player and state.characters[n].alive}


def claim_row(rnd: Round, npc: str, claim) -> dict[str, Any]:
    """A claim as the listener weighs it (D33). An accusation also shows what the speaker gave for it (the other
    facts the same speaker told this listener this round) and what the listener already knows that backs it,
    so a bare accusation reads as bare and a backed one as backed. A detail said but not credited as a fact (the
    speaker does not hold it) is still in the words the listener perceived; the row says only that nothing
    behind the accusation can be checked, so it never contradicts those words (D54)."""
    world, state = rnd.world, rnd.state
    row: dict[str, Any] = {"id": claim.id, "claim": world.facts[claim.fact].text, "from": rnd.name(claim.speaker)}
    definition = world.facts[claim.fact]
    if definition.kind != FactKind.ACCUSATION:
        return row
    given = [world.facts[c.fact].text for c in state.characters[npc].claims
             if c.speaker == claim.speaker and c.round == claim.round and c.id != claim.id
             and world.facts[c.fact].kind != FactKind.ACCUSATION]
    row["evidence given"] = given or "none you can check: only their word"
    known = [world.facts[f].text for f in definition.supported_by if believes(state, npc, f)]
    if known:
        row["you already know"] = known
    return row


def joined(problems: list[str]) -> str | None:
    """One problem as it is; several numbered, so the agent fixes them all in its one retry (D53)."""
    if not problems:
        return None
    if len(problems) == 1:
        return problems[0]
    return f"{len(problems)} problems, fix them all: " + " ".join(f"({i}) {p}" for i, p in enumerate(problems, 1))
