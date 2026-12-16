"""What each actor knows and sees: the building blocks every briefing shares (principle 5)."""

from typing import Any

from gm.models.social import FactKind, SocialState, SocialWorld
from gm.social.commands import menu
from gm.social.conversations import is_shout, may_tell
from gm.social.engine import default_audience
from gm.social.grid import area_of
from gm.social.round import Round, label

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
            card = world.characters[name].card
            row["looks"] = card.appearance if card else world.characters[name].inspect
            visible = [i for i, h in state.holders.items() if h == name and world.items[i].visible]
            row["holding"] = visible
            names = {s.name for s in me.statuses}
            shown = [STATUS_WORDS.get(s.name, s.name.replace("_", " ")) + (f" at {s.target}" if s.target else "")
                     for s in me.statuses if not (s.name == "detained" and "held_still" in names)]
            if shown:
                row["status"] = shown
        rows.append(row)
    return rows


# How a status reads to a model: being made to stay put is not the same as being unable to dodge (D19).
STATUS_WORDS = {
    "detained": "detained (cannot move away, but still quick enough to dodge)",
    "held_still": "held still (tied down: cannot dodge)",
    "climbing": "climbing the stairs (slowed: cannot dodge)",
    "standoff": "rifle raised",
}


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
    state = rnd.state
    here = area_of(rnd.world, state, npc)
    return [c for c, st in state.characters.items() if c != npc and st.alive and area_of(rnd.world, state, c) == here]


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


def told_by_reply(rnd: Round, npc: str, reply, addressed_by: str | None) -> list[str]:
    """Whom the reply's words would tell, the way the engine will apply them."""
    present = people_here(rnd, npc)
    speech = rnd.world.rules.speech_command
    if not (reply.words or reply.command == speech):
        return []
    # With another command the words go to the default audience (D27), as apply_npc_turn says them.
    to = (reply.params.get("to") if reply.command == speech else None) or default_audience(rnd, npc, addressed_by)
    if is_shout(to):
        return present
    named = [t for t in (to if isinstance(to, list) else [to]) if t in present]
    return named or present


def accusations(world: SocialWorld) -> list[dict[str, str]]:
    return [{"id": f, "text": d.text.replace(" (true)", "")} for f, d in world.facts.items()
            if d.kind == FactKind.ACCUSATION]


def handles(rnd: Round) -> dict[str, list[str]]:
    world = rnd.world
    return {"characters": list(world.characters), "fixtures": list(world.fixtures),
            "items": [i for i in world.items if i in rnd.state.holders], "rooms": list(world.areas) + ["home"]}


def lines_heard(rnd: Round, viewer: str) -> list[dict[str, Any]]:
    """Lines the viewer heard (participant) or saw as a gesture in her room."""
    world, state = rnd.world, rnd.state
    out = []
    for line in rnd.lines:
        if line["speaker"] == viewer or viewer in line["listeners"]:
            out.append(line)
        elif not line["words"] and area_of(world, state, line["speaker"]) == area_of(world, state, viewer):
            out.append(line)
    return out


def attitude_words(world: SocialWorld, state: SocialState) -> dict[str, str]:
    """For /state: how each NPC seems toward the player, in words (never scores)."""
    player = world.player_id
    return {world.characters[n].name: label(world, state, n, player) for n in state.characters
            if n != player and state.characters[n].alive}
