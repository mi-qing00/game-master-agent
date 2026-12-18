"""World events: what physically happened, and who perceived it.

After every legal action the engine turns the tool results into neutral
WorldEvents, then delivers each one to everyone who could perceive it:

- the player's journal, if the player did it, was its target, or it happened in their zone;
- each NPC's memory, if it happened in the NPC's zone or right next to them.

Refused and declined requests produce no events: nothing happened in the world.
The narration is never delivered to anyone, because it is fiction, not fact.
Each viewer gets the event in their own words ("you" vs "the traveler").
"""

from gm.core.grid import Grid, adjacent
from gm.models import (
    PLAYER,
    EquipEffect,
    GameState,
    JournalEntry,
    MemoryEntry,
    Notice,
    NoticeKind,
    NpcState,
    ToolCall,
    World,
    WorldEvent,
)

MEMORY_LIMIT = 20
JOURNAL_NOTICE_KINDS = {NoticeKind.DISCOVERY, NoticeKind.MODE}


def _pos(state: GameState, actor: str):
    return state.player.pos if actor == PLAYER else state.entities[actor].pos


def events_from_call(world: World, state: GameState, call: ToolCall) -> list[WorldEvent]:
    """Neutral events for one legal tool call, using the state right after the whole step."""
    if not call.result.ok:
        return []
    grid = Grid(world)
    actor, data = call.actor, call.result.data
    action = call.proposal.get("action")
    argument = call.proposal.get("argument", {})
    here = _pos(state, actor)

    def make(kind: str, target: str | None = None, pos=here, **detail) -> WorldEvent:
        return WorldEvent(actor=actor, action=kind, target=target, detail=detail, pos=pos, zone=grid.zone_of(pos))

    if action == "move":
        if data.get("steps", 0) == 0:
            return []
        end = tuple(data["end"])
        start_zone = grid.zone_of(tuple(data["start"]))
        return [make("move", pos=end, to=argument.get("to") or argument.get("direction"),
                     arrived=data.get("arrived"), entered=data.get("zone") if data.get("zone") != start_zone else None)]
    if action == "attack":
        events = [make("attack", data["target"], hit=data["hit"])]
        if data.get("defeated"):
            target = data["target"]
            events.append(WorldEvent(actor=target, action="defeated", pos=_pos(state, target),
                                     zone=grid.zone_of(_pos(state, target))))
        return events
    if action == "use_item":
        effect = world.items[argument["item"]].effect
        if isinstance(effect, EquipEffect):
            return [make("equip", item=argument["item"])]
        return [make("trade", data.get("target"), gave=data.get("gave"), received=data.get("received"))]
    if action == "interact":
        if data.get("opened"):
            return [make("open", data["target"])]
        return [make("talk", data["target"], say=data.get("player_said"), dialogue=data.get("dialogue"),
                     about=data.get("about"))]
    return []


def render(world: World, event: WorldEvent, viewer: str) -> str:
    """The event in the viewer's own words."""

    def name(who: str | None) -> str:
        if who is None:
            return ""
        if who == viewer:
            return "you"
        if who == PLAYER:
            return "the traveler"
        display = world.display_name(who)
        return display if display != who else f"the {who}"

    subject = name(event.actor)
    is_you = subject == "you"

    def verb(base: str, third: str) -> str:
        return base if is_you else third

    target = name(event.target)
    d = event.detail
    if event.action == "move":
        destination = d.get("to")
        where = f" into the {d['entered']}" if d.get("entered") else ""
        if destination in world.entities or destination == PLAYER:
            text = f"{subject} {verb('walk', 'walks')} towards {name(destination)}{where}"
        elif destination in world.zones:
            preposition = "into" if d.get("entered") == destination else "towards"
            text = f"{subject} {verb('walk', 'walks')} {preposition} the {destination}"
        else:
            text = f"{subject} {verb('walk', 'walks')} {destination}{where}"
    elif event.action == "attack":
        outcome = verb("hit", "hits") if d.get("hit") else verb("miss", "misses")
        text = f"{subject} {verb('attack', 'attacks')} {target} and {outcome}"
    elif event.action == "defeated":
        text = f"{subject} {verb('fall', 'falls')}, defeated"
    elif event.action == "trade":
        gave, got = d.get("gave"), d.get("received")
        text = f"{subject} {verb('hand', 'hands')} {target} the {gave} and {verb('receive', 'receives')} the {got}"
    elif event.action == "equip":
        text = f"{subject} {verb('draw', 'draws')} the {d.get('item')}"
    elif event.action == "open":
        text = f"{subject} {verb('open', 'opens')} the {event.target}"
    elif event.action == "talk":
        said, about = d.get("say"), d.get("about")
        wordless = {
            "ask_for": f"{subject} {verb('ask', 'asks')} {target} for the {about}" if about else None,
            "ask_about": f"{subject} {verb('ask', 'asks')} {target} about the {about}" if about else None,
            "ask_for_help": f"{subject} {verb('ask', 'asks')} {target} for advice",
            "bargain": f"{subject} {verb('try', 'tries')} to strike a deal with {target}",
            "threaten": f"{subject} {verb('threaten', 'threatens')} {target}",
            "farewell": f"{subject} {verb('take', 'takes')} leave of {target}",
        }.get(d.get("dialogue") or "")
        if said:
            text = f'{subject} {verb("say", "says")} to {target}: "{said}"'
        else:
            text = wordless or f"{subject} {verb('start', 'starts')} talking to {target}"
    else:
        text = f"{subject} {event.action} {target}".strip()
    text = text[:1].upper() + text[1:]
    return text if text.endswith(('.', '!', '?', '"')) else text + "."


def _player_perceives(world: World, state: GameState, event: WorldEvent) -> bool:
    if PLAYER in (event.actor, event.target):
        return True
    return event.zone is not None and event.zone == Grid(world).zone_of(state.player.pos)


def _npc_perceives(world: World, state: GameState, npc: str, event: WorldEvent) -> bool:
    me = state.entities[npc].pos
    return npc in (event.actor, event.target) or adjacent(me, event.pos) or (
        event.zone is not None and event.zone == Grid(world).zone_of(me)
    )


def deliver(world: World, state: GameState, events: list[WorldEvent], notices: list[Notice]) -> None:
    """Write events into the player's journal and each NPC's memory (mutates state)."""
    turn = state.turn
    for event in events:
        if _player_perceives(world, state, event):
            state.journal.append(JournalEntry(turn=turn, text=render(world, event, PLAYER)))
        for name, entity in state.entities.items():
            if not isinstance(entity, NpcState) or not _npc_perceives(world, state, name, event):
                continue
            heard = event.action == "talk" and event.detail.get("say")
            entity.memory.append(MemoryEntry(turn=turn, kind="heard" if heard else "saw",
                                             text=render(world, event, name)))
            del entity.memory[:-MEMORY_LIMIT]
    for notice in notices:
        if notice.kind in JOURNAL_NOTICE_KINDS:
            state.journal.append(JournalEntry(turn=turn, text=notice.text))


def record_speech(world: World, state: GameState, npc: str, line: str, fact_ids: list[str]) -> None:
    """An NPC said something: it becomes part of their memory and the player's journal,
    and the facts they were allowed to share are marked as told."""
    entity = state.entities[npc]
    assert isinstance(entity, NpcState)
    entity.memory.append(MemoryEntry(turn=state.turn, kind="said", text=line))
    del entity.memory[:-MEMORY_LIMIT]
    definition = world.entities[npc]
    facts = {f.id: f for f in getattr(definition, "facts", [])}
    for fact_id in fact_ids:
        if fact_id not in entity.told:
            entity.told.append(fact_id)
        for mentioned in facts[fact_id].mentions if fact_id in facts else []:
            if mentioned not in state.player.known:
                state.player.heard_of.setdefault(mentioned, world.said_to_be_in(mentioned))
    state.journal.append(JournalEntry(turn=state.turn, text=f'{world.display_name(npc)} said: "{line}"'))
