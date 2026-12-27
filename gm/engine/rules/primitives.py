"""Requirement and effect primitives that world data combines into commands and rules (brief C1).

One primitive per function, each registered by name. A node in the world file is
{"op": <name>, ...arguments}; an argument may be a literal id, "actor", "target", or "$param" for a
command parameter. A new requirement or effect kind is the only reason to touch this file: a new
character, item or rule is a world-file change.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from gm.engine.models.world import FactKind, Node, Status
from gm.engine.rules.grid import area_of, goals_for, next_to, path_to, people_in, position
from gm.engine.rules.minds import believe, believes, label, persuasion_roll
from gm.engine.rules.round import Round

if TYPE_CHECKING:
    from gm.engine.models.world import SocialWorld

Failure = tuple[str, str]  # (reason code, message the model can read)


class Seen(StrEnum):
    """What an effect looks like to the people in the room, for the loader's look check (D46, D43.5).

    A rule or command whose effects change something people can see must say how it looks: a rule by its
    `look`, a command by its broadcast `describe`, or either by an effect that writes its own record
    (a notice, an ending). Otherwise the world changes with nothing in anyone's view of it.
    """

    UNSEEN = "unseen"  # a change inside someone (a belief) or engine bookkeeping
    TELLS = "tells"    # records its own chronicle text
    SHOWS = "shows"    # a visible change with no text of its own


@dataclass
class Ctx:
    rnd: Round
    actor: str
    params: dict[str, Any] = field(default_factory=dict)
    facts: list[str] = field(default_factory=list)
    persuade: bool = False
    out: dict[str, Any] = field(default_factory=dict)

    def get(self, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        if value == "actor":
            return self.actor
        if value == "target":
            return self.params.get("target")
        if value.startswith("$"):
            return self.params.get(value[1:])
        return value


Requirement = Callable[[Ctx, Node], Failure | None]
Effect = Callable[[Ctx, Node], None]

Sight = Seen | Callable[[Node, "SocialWorld"], Seen]

Remedy = Callable[[Ctx, Node], str | None]

REQUIREMENTS: dict[str, tuple[Requirement, tuple[str, ...]]] = {}
# D53: what would make a failed requirement hold, worked out from world data and the actor's own commands, so a
# refusal says what would work and not only what failed. Optional per requirement; never a hidden fact.
REMEDIES: dict[str, Remedy] = {}
EFFECTS: dict[str, tuple[Effect, tuple[str, ...]]] = {}
EFFECT_SIGHT: dict[str, Sight] = {}


def requirement(name: str, *args: str) -> Callable[[Requirement], Requirement]:
    def register(fn: Requirement) -> Requirement:
        REQUIREMENTS[name] = (fn, args)
        return fn
    return register


def remedy(name: str) -> Callable[[Remedy], Remedy]:
    """Register what would make the requirement `name` hold (D53)."""
    def register(fn: Remedy) -> Remedy:
        REMEDIES[name] = fn
        return fn
    return register


def effect(name: str, *args: str, seen: Sight) -> Callable[[Effect], Effect]:
    """Register an effect. `seen` is required, so a new effect cannot slip past the loader's look check."""
    def register(fn: Effect) -> Effect:
        EFFECTS[name] = (fn, args)
        EFFECT_SIGHT[name] = seen
        return fn
    return register


def check_node(node: Node) -> list[str]:
    """Problems with one requirement or effect node, for the world loader."""
    op = node.get("op")
    table = REQUIREMENTS if op in REQUIREMENTS else EFFECTS if op in EFFECTS else None
    if table is None:
        return [f"unknown primitive {op!r}"]
    problems = [f"{op} needs {arg!r}" for arg in table[op][1] if arg not in node]
    for key in ("all", "any", "none"):
        for child in node.get(key, []):
            problems += check_node(child)
    for case in node.get("cases", []):
        for child in [*case.get("when", []), *case.get("then", [])]:
            problems += check_node(child)
    return problems


def sight(world: "SocialWorld", node: Node) -> Seen:
    seen = EFFECT_SIGHT[node["op"]]
    return seen(node, world) if callable(seen) else seen


def shown_without_words(world: "SocialWorld", nodes: list[Node], told: bool = False) -> list[str]:
    """The visible effects in `nodes` that nothing describes: no effect beside them (or around them, for
    the branches of `cases`) writes its own record. For the loader: they need a look."""
    told = told or any(sight(world, n) is Seen.TELLS for n in nodes)
    unseen: list[str] = []
    for node in nodes:
        if node.get("op") == "cases":
            for case in node.get("cases", []):
                unseen += shown_without_words(world, case.get("then", []), told)
        elif not told and sight(world, node) is Seen.SHOWS:
            unseen.append(" ".join(str(node[k]) for k in ("op", "name", "item", "fixture") if k in node))
    return unseen


def _status_sight(node: Node, world: "SocialWorld") -> Seen:
    look = world.rules.statuses.get(node["name"])
    return Seen.UNSEEN if look is not None and look.hidden else Seen.SHOWS


def first_failure(ctx: Ctx, nodes: list[Node]) -> Failure | None:
    """The first requirement that fails, its message followed by what would make it hold, when that is known.

    `ctx.out["about"]` names the people and things the failure is a fact about, so whoever is told of it can be
    told only what they could perceive (D64), and `ctx.out["plain"]` is the message without the remedy. A
    requirement sets `about` itself when its arguments do not say it."""
    for node in nodes:
        for key in ("about", "plain"):
            ctx.out.pop(key, None)
        fn, _ = REQUIREMENTS[node["op"]]
        failure = fn(ctx, node)
        if failure is not None:
            ctx.out.setdefault("about", _handles_in(ctx, node))
            ctx.out.setdefault("plain", failure[1])
            way = REMEDIES[node["op"]](ctx, node) if node["op"] in REMEDIES else None
            return (failure[0], f"{failure[1]} {way}") if way else failure
    return None


def _handles_in(ctx: Ctx, node: Node) -> list[str]:
    values = [ctx.get(v) for k, v in node.items() if k != "op"]
    flat = [x for v in values for x in (v if isinstance(v, list) else [v])]
    known = {*ctx.rnd.world.characters, *ctx.rnd.world.items, *ctx.rnd.world.fixtures}
    return [x for x in flat if isinstance(x, str) and x in known]


def requirements_hold(ctx: Ctx, nodes: list[Node]) -> bool:
    return first_failure(ctx, nodes) is None


def run_effects(ctx: Ctx, nodes: list[Node], **extra: Any) -> None:
    ctx.out.update(extra)
    for node in nodes:
        if ctx.rnd.state.ending is not None and node["op"] != "end_game":
            return
        fn, _ = EFFECTS[node["op"]]
        fn(ctx, node)


def _name(ctx: Ctx, who: str | None) -> str:
    return ctx.rnd.name(who)


# ====================================================================== requirements


@requirement("holds", "item")
def _holds(ctx: Ctx, node: Node) -> Failure | None:
    item, who = ctx.get(node["item"]), ctx.get(node.get("who", "actor"))
    if ctx.rnd.state.holders.get(item) != who:
        ctx.out["about"] = [who] if who == ctx.actor else [who, item]
        if who == ctx.actor:
            return "item_not_in_inventory", f"{_name(ctx, who)} is not holding the {_name(ctx, item)}."
        return "target_lacks_item", f"{_name(ctx, who)} is not holding the {_name(ctx, item)}."
    return None


def pick_up_verbs(rnd: Round, actor: str) -> list[str]:
    """The actor's commands that put an item in its own hands (their effects move an item to "actor")."""
    world = rnd.world
    verbs = []
    for cid in world.characters[actor].commands:
        command = world.commands[cid]
        if any(e.get("op") == "transfer_item" and e.get("to") == "actor" for e in command.effects):
            verbs.append(command.name)
    return verbs


def in_plain_view(rnd: Round, actor: str, item: str) -> bool:
    """`actor` can see the item: someone in the room holds it openly, or it lies in the open there."""
    world, state = rnd.world, rnd.state
    holder = state.holders.get(item)
    return holder is not None and world.items[item].visible and area_of(world, state, holder) == area_of(
        world, state, actor)


def can_perceive(rnd: Round, actor: str, thing: str) -> bool:
    """`actor` can see this person, fixture or item from where it stands; what it holds and itself, always."""
    world, state = rnd.world, rnd.state
    if thing == actor or state.holders.get(thing) == actor:
        return True
    if thing in world.items:
        return in_plain_view(rnd, actor, thing)
    return area_of(world, state, thing) == area_of(world, state, actor)


def holding_remedy(rnd: Round, actor: str, item: str) -> str:
    """What it would take for `actor` to hold `item`, in words that give away nothing it cannot see (D53):
    whose hands it is in only when that is in plain view; where a hidden item lies, never."""
    holder, state = rnd.state.holders.get(item), rnd.state
    name = rnd.name(actor)
    if holder in state.characters and holder != actor and in_plain_view(rnd, actor, item):
        return f"The {rnd.name(item)} is in {rnd.name(holder)}'s hands."
    verbs = pick_up_verbs(rnd, actor)
    if verbs:
        return f"{name} would have to {verbs[0]} it first, where it lies."
    return f"{name} has no way to pick things up; only someone who can could fetch it."


@remedy("holds")
def _holds_remedy(ctx: Ctx, node: Node) -> str | None:
    who = ctx.get(node.get("who", "actor"))
    return holding_remedy(ctx.rnd, ctx.actor, ctx.get(node["item"])) if who == ctx.actor else None


@requirement("target_holds", "item")
def _target_holds(ctx: Ctx, node: Node) -> Failure | None:
    return _holds(ctx, {"item": node["item"], "who": "target"})


@requirement("same_area", "who")
def _same_area(ctx: Ctx, node: Node) -> Failure | None:
    world, state = ctx.rnd.world, ctx.rnd.state
    targets = ctx.get(node["who"])
    here = area_of(world, state, ctx.actor)
    for target in targets if isinstance(targets, list) else [targets]:
        if target == "everyone":
            continue
        if area_of(world, state, target) != here:
            ctx.out["about"] = [target]
            return "not_same_area", f"{_name(ctx, target)} is not in the {here} with {_name(ctx, ctx.actor)}."
    return None


@requirement("adjacent", "who")
def _adjacent(ctx: Ctx, node: Node) -> Failure | None:
    world, state = ctx.rnd.world, ctx.rnd.state
    target = ctx.get(node["who"])
    here, there = position(world, state, ctx.actor), position(world, state, target)
    if here is None or there is None or not next_to(world, here, there):
        ctx.out["reach"] = target  # D49: where standing would make this pass
        return "target_not_adjacent", f"{_name(ctx, target)} is not next to {_name(ctx, ctx.actor)}."
    return None


@requirement("at_fixture", "fixture")
def _at_fixture(ctx: Ctx, node: Node) -> Failure | None:
    return _adjacent(ctx, {"who": node["fixture"]})


@requirement("target_tag", "tag")
def _target_tag(ctx: Ctx, node: Node) -> Failure | None:
    who = ctx.get(node.get("who", "target"))
    if node["tag"] not in ctx.rnd.world.characters.get(who, _NOBODY).tags:
        return "requirement_failed", f"{_name(ctx, who)} is not {node['tag']}."
    return None


@requirement("target_not_tag", "tag")
def _target_not_tag(ctx: Ctx, node: Node) -> Failure | None:
    who = ctx.get(node.get("who", "target"))
    if node["tag"] in ctx.rnd.world.characters.get(who, _NOBODY).tags:
        return "requirement_failed", f"{_name(ctx, who)} is {node['tag']}."
    return None


class _Nobody:
    tags: list[str] = []


_NOBODY = _Nobody()


@requirement("knows", "fact")
def _knows(ctx: Ctx, node: Node) -> Failure | None:
    who, fact = ctx.get(node.get("who", "actor")), ctx.get(node["fact"])
    if not believes(ctx.rnd.state, who, fact):
        return "not_known", f"{_name(ctx, who)} does not know that ({fact})."
    return None


@requirement("fixture_state", "fixture", "state")
def _fixture_state(ctx: Ctx, node: Node) -> Failure | None:
    fixture = ctx.get(node["fixture"])
    wanted = node["state"]
    if ctx.rnd.state.fixtures.get(fixture) != wanted:
        return "fixture_state", f"{_name(ctx, fixture)} is not {wanted}."
    return None


def _has_status(ctx: Ctx, who: str, name: str, target: str | None) -> bool:
    return any(s.name == name and (target is None or s.target == target)
               for s in ctx.rnd.state.characters[who].statuses)


@requirement("status", "who", "name")
def _status(ctx: Ctx, node: Node) -> Failure | None:
    who, target = ctx.get(node["who"]), ctx.get(node.get("target"))
    if who not in ctx.rnd.state.characters or not _has_status(ctx, who, node["name"], target):
        return "status", f"{_name(ctx, who)} is not {node['name']}."
    return None


@requirement("status_ending", "who", "name")
def _status_ending(ctx: Ctx, node: Node) -> Failure | None:
    """The status lasts through this round and no further (checked by round-end rules)."""
    who = ctx.get(node["who"])
    if not any(s.name == node["name"] and s.until == ctx.rnd.number for s in ctx.rnd.state.characters[who].statuses):
        return "status", f"{_name(ctx, who)} is not {node['name']} to the end of this round."
    return None


@requirement("not_status", "who", "name")
def _not_status(ctx: Ctx, node: Node) -> Failure | None:
    who, target = ctx.get(node["who"]), ctx.get(node.get("target"))
    if who in ctx.rnd.state.characters and _has_status(ctx, who, node["name"], target):
        return "status", f"{_name(ctx, who)} is {node['name']}."
    return None


ANYONE_HERE = "anyone_here"


@requirement("attitude", "toward")
def _attitude(ctx: Ctx, node: Node) -> Failure | None:
    """The actor's attitude label toward someone is one of `is`, and none of `not`. `toward: "anyone_here"`
    holds when it is so toward at least one other living person in the same room (an aim such as "someone
    here has become your enemy", D46)."""
    who = ctx.get(node.get("who", "actor"))

    def fits(toward: str) -> bool:
        feeling = label(ctx.rnd.world, ctx.rnd.state, who, toward)
        return ("is" not in node or feeling in node["is"]) and feeling not in node.get("not", [])

    if node["toward"] == ANYONE_HERE:
        world, state = ctx.rnd.world, ctx.rnd.state
        here = area_of(world, state, who)
        if any(other != who and c.alive and area_of(world, state, other) == here and fits(other)
               for other, c in state.characters.items()):
            return None
        return "attitude", f"{_name(ctx, who)} feels that way toward no one here."
    toward = ctx.get(node["toward"])
    if not fits(toward):
        feeling = label(ctx.rnd.world, ctx.rnd.state, who, toward)
        return "attitude", f"{_name(ctx, who)} is {feeling} toward {_name(ctx, toward)}."
    return None


@requirement("standoff_ready", "target")
def _standoff_ready(ctx: Ctx, node: Node) -> Failure | None:
    """A standoff with the target declared on an earlier round (one round to intervene, C2)."""
    target = ctx.get(node["target"])
    ready = any(s.name == "standoff" and s.target == target and s.since < ctx.rnd.number
                and (s.until is None or s.until >= ctx.rnd.number)
                for s in ctx.rnd.state.characters[ctx.actor].statuses)
    if not ready:
        return "no_standoff", f"{_name(ctx, ctx.actor)} has not yet held {_name(ctx, target)} at gunpoint a full round."
    return None


@requirement("alive", "who")
def _alive(ctx: Ctx, node: Node) -> Failure | None:
    who = ctx.get(node["who"])
    if who in ctx.rnd.state.characters and not ctx.rnd.state.characters[who].alive:
        return "target_dead", f"{_name(ctx, who)} is dead."
    return None


@requirement("turn_at_least", "turn")
def _turn_at_least(ctx: Ctx, node: Node) -> Failure | None:
    if ctx.rnd.number < node["turn"]:
        return "requirement_failed", f"not before turn {node['turn']}."
    return None


@requirement("received", "item")
def _received(ctx: Ctx, node: Node) -> Failure | None:
    who = ctx.get(node.get("who", "actor"))
    if node["item"] not in ctx.rnd.state.characters[who].received:
        return "requirement_failed", f"{_name(ctx, who)} has not received the {node['item']}."
    return None


@requirement("is", "who", "value")
def _is(ctx: Ctx, node: Node) -> Failure | None:
    if ctx.get(node["who"]) != ctx.get(node["value"]):
        return "requirement_failed", f"{_name(ctx, ctx.get(node['who']))} is not {node['value']}."
    return None


@requirement("not_self", "who")
def _not_self(ctx: Ctx, node: Node) -> Failure | None:
    if ctx.get(node["who"]) == ctx.actor:
        return "wrong_target", f"{_name(ctx, ctx.actor)} cannot do that to themselves."
    return None


@requirement("can_see", "what")
def _can_see(ctx: Ctx, node: Node) -> Failure | None:
    """Characters and fixtures in the area; items the actor holds or visible items held nearby."""
    world, state = ctx.rnd.world, ctx.rnd.state
    what = ctx.get(node["what"])
    here = area_of(world, state, ctx.actor)
    if what in world.items:
        if state.holders[what] == ctx.actor or in_plain_view(ctx.rnd, ctx.actor, what):
            return None
        return "not_visible", f"{_name(ctx, ctx.actor)} cannot see the {_name(ctx, what)}."
    if area_of(world, state, what) != here:
        return "not_same_area", f"the {_name(ctx, what)} is not in the {here}."
    return None


@requirement("helper", "attitude")
def _helper(ctx: Ctx, node: Node) -> Failure | None:
    """Another living character in the area who will lend a hand: its attitude toward the actor is one of
    `attitude`, or (optional `against_target`) its attitude toward the target is one of those. Someone who
    already wants the target held helps hold him, however warm he is toward the one tying the knots (D49:
    the Hunter, rifle levelled at the exposed beast, told the girl "Tie his arms" and was not counted)."""
    world, state = ctx.rnd.world, ctx.rnd.state
    here = area_of(world, state, ctx.actor)
    target = ctx.params.get("target")
    against = node.get("against_target", [])
    for other, me in state.characters.items():
        if other in (ctx.actor, target) or not me.alive or area_of(world, state, other) != here:
            continue
        if other == world.player_id:
            continue
        willing = label(world, state, other, ctx.actor) in node["attitude"]
        opposed = bool(target) and target in state.characters and label(world, state, other, target) in against
        if willing or opposed:
            ctx.out["helper"] = other
            return None
    return "no_helper", f"nobody here is willing to help {_name(ctx, ctx.actor)} hold them down."


@requirement("reachable", "to")
def _reachable(ctx: Ctx, node: Node) -> Failure | None:
    """A walk that cannot get there is refused, not logged as done with no step taken."""
    world, state = ctx.rnd.world, ctx.rnd.state
    place = ctx.get(node["to"])
    goals = goals_for(world, state, ctx.actor, place)
    ctx.out["about"] = []  # the way there, not the place: she named where she wants to go
    if not goals:
        return "no_place", f"there is no way to stand at {_name(ctx, place)}."
    if path_to(world, state, ctx.actor, goals) is None:
        return "no_path", (f"{_name(ctx, ctx.actor)} cannot get to {_name(ctx, place)} right now: "
                           "people or furniture are in the way.")
    return None


@requirement("any", "any")
def _any(ctx: Ctx, node: Node) -> Failure | None:
    failures = []
    for child in node["any"]:
        failure = first_failure(ctx, [child])
        if failure is None:
            return None
        failures.append((failure, ctx.out["about"], ctx.out["plain"]))
    first, ctx.out["about"], ctx.out["plain"] = failures[0]
    return first


@requirement("none", "none")
def _none(ctx: Ctx, node: Node) -> Failure | None:
    """Holds when no child holds: "he has not been fed" is `none: [received stew]` (D47)."""
    for child in node["none"]:
        if first_failure(ctx, [child]) is None:
            return "requirement_failed", f"not wanted: {child.get('op')} holds."
    return None


@requirement("within_reach", "item")
def _within_reach(ctx: Ctx, node: Node) -> Failure | None:
    """The item lies at a fixture the actor stands at or next to (a drawer, a shelf), not in anyone's hands.
    The refusal says where it lies only when that is in plain view (D53)."""
    world, state = ctx.rnd.world, ctx.rnd.state
    item = ctx.get(node["item"])
    holder = state.holders.get(item)
    near = holder in world.fixtures and next_to(world, position(world, state, ctx.actor), world.fixtures[holder].pos)
    if near:
        return None
    if holder in world.fixtures:
        ctx.out["reach"] = holder
    if holder != ctx.actor and not in_plain_view(ctx.rnd, ctx.actor, item):
        return "not_within_reach", f"{_name(ctx, ctx.actor)} cannot see the {_name(ctx, item)} from there."
    if holder in world.fixtures:
        return "not_within_reach", f"{_name(ctx, ctx.actor)} is not next to {_name(ctx, holder)}."
    return "not_within_reach", f"the {_name(ctx, item)} is not lying anywhere to be taken."


@remedy("within_reach")
def _within_reach_remedy(ctx: Ctx, node: Node) -> str | None:
    """An item in someone's hands is not lying anywhere; say whose, when that is in plain view (D53)."""
    item = ctx.get(node["item"])
    holder = ctx.rnd.state.holders.get(item)
    if holder in ctx.rnd.state.characters and in_plain_view(ctx.rnd, ctx.actor, item):
        return f"It is in {_name(ctx, holder)}'s hands."
    return None


# ====================================================================== effects


@effect("move", "to", seen=Seen.SHOWS)
def _move(ctx: Ctx, node: Node) -> None:
    world, state = ctx.rnd.world, ctx.rnd.state
    place = ctx.get(node["to"])
    # With the reachable requirement, "moved": 0 means the walker was already there.
    path = path_to(world, state, ctx.actor, goals_for(world, state, ctx.actor, place))
    if path is None:
        # A world whose move command lacks the reachable requirement: say so rather than report a walk.
        ctx.rnd.log("no_path", actor=ctx.actor, to=place)
        path = []
    if path:
        state.characters[ctx.actor].pos = path[-1]
    ctx.out["moved"] = len(path)
    ctx.out["arrived_area"] = area_of(world, state, ctx.actor)
    fixture = world.fixtures.get(place) if isinstance(place, str) else None
    if fixture is not None and fixture.on_arrive and next_to(world, state.characters[ctx.actor].pos, fixture.pos):
        ctx.rnd.log("arrived", actor=ctx.actor, fixture=place)
        run_effects(Ctx(rnd=ctx.rnd, actor=ctx.actor, params={"target": place}, out=ctx.out), fixture.on_arrive)


@effect("transfer_item", "item", "to", seen=Seen.TELLS)
def _transfer_item(ctx: Ctx, node: Node) -> None:
    item, to = ctx.get(node["item"]), ctx.get(node["to"])
    state = ctx.rnd.state
    giver = state.holders[item]
    state.holders[item] = to
    if to != giver and to in state.characters and item not in state.characters[to].received:
        state.characters[to].received.append(item)
    ctx.rnd.log("effect", op="transfer_item", item=item, frm=giver, to=to)
    if to == giver:
        return
    people = [p for p in dict.fromkeys([ctx.actor, giver, to]) if p in state.characters]
    if giver in ctx.rnd.world.fixtures:
        text = f"{_name(ctx, to)} takes the {_name(ctx, item)}."
    else:
        text = f"The {_name(ctx, item)} passes from {_name(ctx, giver)} to {_name(ctx, to)}."
    ctx.rnd.chronicle.record("notice", text, witnesses=ctx.rnd.chronicle.policy.only(*people),
                             actor=ctx.actor, targets=[p for p in people if p != ctx.actor],
                             area=area_of(ctx.rnd.world, state, ctx.actor), importance="low", item=item)


@effect("consume", "item", seen=Seen.SHOWS)
def _consume(ctx: Ctx, node: Node) -> None:
    item = ctx.get(node["item"])
    ctx.rnd.state.holders.pop(item, None)
    ctx.rnd.log("effect", op="consume", item=item)


@effect("reveal", "fact", "to", seen=lambda node, world: Seen.SHOWS if node["to"] == "area" else Seen.UNSEEN)
def _reveal(ctx: Ctx, node: Node) -> None:
    """First-hand knowledge: to the actor, the target, or everyone alive in the actor's area."""
    world, state = ctx.rnd.world, ctx.rnd.state
    fact, to = ctx.get(node["fact"]), node["to"]
    if to == "area":
        who = people_in(world, state, area_of(world, state, ctx.actor))
    else:
        who = [ctx.get(to)]
    for name in who:
        believe(ctx.rnd, name, fact, "seen")
    ctx.rnd.log("effect", op="reveal", fact=fact, to=who)


@effect("notice", "text", seen=Seen.TELLS)
def _notice(ctx: Ctx, node: Node) -> None:
    """A visible happening with no fact behind it: everyone in the area sees and remembers it."""
    world, state = ctx.rnd.world, ctx.rnd.state
    text = node["text"].format(actor=_name(ctx, ctx.actor), target=_name(ctx, ctx.params.get("target")))
    here = area_of(world, state, ctx.actor)
    ctx.rnd.chronicle.record("notice", text, witnesses=ctx.rnd.chronicle.policy.room(ctx.rnd, here),
                             actor=ctx.actor, area=here, importance="normal")


@effect("set_fixture_state", "fixture", "state", seen=Seen.SHOWS)
def _set_fixture_state(ctx: Ctx, node: Node) -> None:
    fixture = ctx.get(node["fixture"])
    ctx.rnd.state.fixtures[fixture] = node["state"]
    ctx.rnd.log("effect", op="set_fixture_state", fixture=fixture, state=node["state"])


@effect("set_status", "who", "name", seen=_status_sight)
def _set_status(ctx: Ctx, node: Node) -> None:
    who = ctx.get(node["who"])
    rounds = node.get("rounds")
    target = ctx.get(node.get("target"))
    me = ctx.rnd.state.characters[who]
    # Renewing a status that already holds (the same name, aimed at the same person) extends it and keeps
    # when it began: a rifle held on someone again is still the rifle raised since last round (D46).
    same = next((s for s in me.statuses if s.name == node["name"] and s.target == target
                 and (s.until is None or s.until >= ctx.rnd.number)), None)
    since = same.since if same else ctx.rnd.number
    me.statuses = [s for s in me.statuses if s.name != node["name"]]
    until = ctx.rnd.number + rounds - 1 if rounds else None
    me.statuses.append(Status(name=node["name"], target=target, since=since, until=until))
    ctx.rnd.log("effect", op="set_status", who=who, status=node["name"], until=until)


@effect("clear_status", "who", "name", seen=_status_sight)
def _clear_status(ctx: Ctx, node: Node) -> None:
    me = ctx.rnd.state.characters[ctx.get(node["who"])]
    me.statuses = [s for s in me.statuses if s.name != node["name"]]


@effect("kill", "who", seen=Seen.SHOWS)
def _kill(ctx: Ctx, node: Node) -> None:
    who = ctx.get(node["who"])
    ctx.rnd.state.characters[who].alive = False
    ctx.rnd.log("effect", op="kill", who=who)


@effect("wound", "who", seen=Seen.SHOWS)
def _wound(ctx: Ctx, node: Node) -> None:
    who = ctx.get(node["who"])
    ctx.rnd.state.characters[who].wounded = True
    ctx.rnd.log("effect", op="wound", who=who)


@effect("count_shot", seen=Seen.UNSEEN)
def _count_shot(ctx: Ctx, node: Node) -> None:
    ctx.rnd.state.shots += 1


@effect("end_game", "ending", seen=Seen.TELLS)
def _end_game(ctx: Ctx, node: Node) -> None:
    if ctx.rnd.state.ending is None:
        rnd, world = ctx.rnd, ctx.rnd.world
        rnd.state.ending = node["ending"]
        rnd.log("ending", ending=node["ending"])
        # D44: the ending closes the chronicle; everyone alive is there for it.
        alive = [c for c, s in rnd.state.characters.items() if s.alive]
        rnd.chronicle.record("ending", f"The night ends: {world.endings[node['ending']].title}.",
                             witnesses=rnd.chronicle.policy.only(*alive), importance="high", after_ending=True,
                             ending=node["ending"])


@effect("cases", "cases", seen=Seen.UNSEEN)
def _cases(ctx: Ctx, node: Node) -> None:
    """The first case whose `when` holds runs its `then`."""
    for case in node["cases"]:
        if requirements_hold(ctx, case.get("when", [])):
            run_effects(ctx, case.get("then", []))
            return


@effect("believe", "fact", seen=Seen.UNSEEN)
def _believe(ctx: Ctx, node: Node) -> None:
    """A rule's conclusion: strong when the rule had a first-hand premise (C2), unless the node says
    `"strong": false`: a conclusion drawn from clues is suspicion, never certainty (D47)."""
    who = ctx.get(node.get("who", "actor"))
    strong = bool(ctx.out.get("rule_strong")) and node.get("strong", True)
    believe(ctx.rnd, who, ctx.get(node["fact"]), "rule", strong=strong)


@effect("inspect", seen=Seen.TELLS)
def _inspect(ctx: Ctx, node: Node) -> None:
    world, state = ctx.rnd.world, ctx.rnd.state
    what = ctx.params["target"]
    if what in world.characters:
        text, facts = world.characters[what].inspect, world.characters[what].inspect_reveals
    elif what in world.fixtures:
        f = world.fixtures[what]
        text, facts = f.inspect, f.reveals
    else:
        item = world.items[what]
        text, facts = " ".join(x for x in (item.inspect, item.use_hint) if x), []
    if what in world.fixtures and state.fixtures.get(what):
        text = f"{text} (It is {state.fixtures[what]}.)"
    ctx.out["inspect"] = text
    name = _name(ctx, what)
    ctx.rnd.chronicle.record("inspected", f"{name}, looked at closely: {text}",
                             witnesses=ctx.rnd.chronicle.policy.only(ctx.actor), actor=ctx.actor, targets=[what],
                             area=area_of(world, state, ctx.actor), importance="high")
    for fact in facts:
        believe(ctx.rnd, ctx.actor, fact, "inspect")


@effect("speak", seen=Seen.TELLS)
def _speak(ctx: Ctx, node: Node) -> None:
    # Late import, a real cycle: speech builds a Ctx and runs effects; this effect is speech.
    from gm.engine.rules.speech import speak

    speak(ctx)


__all__ = ["Ctx", "EFFECTS", "EFFECT_SIGHT", "REQUIREMENTS", "Seen", "check_node", "first_failure",
           "persuasion_roll", "requirements_hold", "run_effects", "shown_without_words", "FactKind"]
