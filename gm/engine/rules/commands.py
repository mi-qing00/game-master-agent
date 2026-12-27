"""The generic command runner for social worlds (brief C1).

check  read-only: is the command on the actor's menu, are its parameters of the right handle
       types, and do its requirements hold? Returns the first refusal with a reason code.
run    check, then the effects, then perception (who saw it), detectors (event, manner, alarming
       reactions, who must judge it) and the world's event rules.

The same runner serves the player and every NPC: a model never changes state any other way.
"""

from dataclasses import dataclass, field
from typing import Any

from gm.engine.models.world import CommandDef, Detector, HandleType, Manner, Rule, SocialWorld, Volume
from gm.engine.rules.grid import area_of
from gm.engine.rules.minds import appraise, matches
from gm.engine.rules.primitives import Ctx, first_failure, requirements_hold, run_effects
from gm.engine.rules.round import Action, Round
from gm.engine.rules.speech import EVERYONE

PLACE_TYPES = {HandleType.CHARACTER, HandleType.FIXTURE, HandleType.AREA}
SEEABLE_TYPES = {HandleType.CHARACTER, HandleType.FIXTURE, HandleType.ITEM}


@dataclass
class Outcome:
    ok: bool
    actor: str
    verb: str
    params: dict[str, Any]
    message: str
    reason: str | None = None
    command: str | None = None
    out: dict[str, Any] = field(default_factory=dict)
    reach: str | None = None  # D49: refused for want of standing next to this person or fixture
    about: list[str] | None = None  # D64: what a failed requirement is a fact about; None: no requirement failed
    plain: str | None = None  # D64: that failure's message without its remedy

    def summary(self) -> dict[str, Any]:
        data = {"ok": self.ok, "actor": self.actor, "command": self.verb, "params": self.params,
                "message": self.message}
        if self.reason:
            data["reason"] = self.reason
        return data


def menu(rnd: Round, actor: str) -> dict[str, CommandDef]:
    """The actor's commands by verb."""
    world = rnd.world
    return {world.commands[c].name: world.commands[c] for c in world.characters[actor].commands}


def command_id(rnd: Round, actor: str, verb: str) -> str | None:
    return rnd.world.command_id(actor, verb)


def _type_failure(rnd: Round, name: str, wanted: HandleType, value: Any) -> tuple[str, str] | None:
    world = rnd.world
    if wanted == HandleType.TEXT:
        return None if isinstance(value, str) else ("malformed_proposal", f"{name} must be words.")
    if wanted == HandleType.VOLUME:
        return None if value in tuple(Volume) else ("malformed_proposal", f"{name} must be one of "
                                                                          f"{[str(v) for v in Volume]}.")
    if wanted == HandleType.AUDIENCE:
        people = value if isinstance(value, list) else [value]
        if value == EVERYONE or people == [EVERYONE]:
            return None
        if not people:
            return "malformed_proposal", f"{name} needs at least one listener."
        for person in people:
            failure = _type_failure(rnd, name, HandleType.CHARACTER, person)
            if failure:
                return failure
        return None
    if not isinstance(value, str):
        return "malformed_proposal", f"{name} must be one name."
    actual = world.handle_type(value)
    if actual is None:
        return "unknown_target", f"there is no '{value}' here."
    allowed = PLACE_TYPES if wanted == HandleType.PLACE else SEEABLE_TYPES if wanted == HandleType.INSPECTABLE \
        else {wanted}
    if actual not in allowed:
        return "wrong_target_type", f"{name} must be a {wanted.value}, but '{value}' is a {actual.value}."
    if actual == HandleType.ITEM and value not in rnd.state.holders:
        return "unknown_target", f"the {value} is gone."
    return None


def shape_failure(rnd: Round, cid: str, verb: str, params: dict[str, Any]) -> tuple[str, str] | None:
    """Params that do not fit the command: missing, unknown, or of the wrong kind. A reply in this state is the
    model's slip, not a fact of the world, so the reply checks send it back (D49) where a world refusal stays."""
    definition = rnd.world.commands[cid]
    extra = set(params) - set(definition.params)
    missing = [p for p in definition.params if p not in params and p not in definition.optional]
    if extra or missing:
        return ("malformed_proposal", f"{verb} takes {sorted(definition.params)}"
                + (f"; missing {missing}" if missing else "") + (f"; unknown {sorted(extra)}" if extra else ""))
    for name, wanted in definition.params.items():
        if name in params:  # an optional param may be left out
            failure = _type_failure(rnd, name, wanted, params[name])
            if failure:
                return failure
    return None


def check(rnd: Round, actor: str, verb: str, params: dict[str, Any]) -> Outcome:
    """Read-only legality check. Never changes state and never rolls dice."""
    def refuse(reason: str, message: str) -> Outcome:
        return Outcome(False, actor, verb, params, message, reason=reason)

    if rnd.state.ending is not None:
        return refuse("game_over", "the night is over.")
    if not rnd.state.characters[actor].alive:
        return refuse("actor_dead", f"{rnd.name(actor)} cannot act.")
    cid = command_id(rnd, actor, verb)
    if cid is None:
        known = ", ".join(menu(rnd, actor))
        return refuse("unknown_action", f"{rnd.name(actor)} has no command '{verb}'. Known: {known}.")
    failure = shape_failure(rnd, cid, verb, params)
    if failure:
        return refuse(*failure)
    definition = rnd.world.commands[cid]
    ctx = Ctx(rnd=rnd, actor=actor, params=params)
    failure = first_failure(ctx, definition.requires)
    if failure:
        return Outcome(False, actor, verb, params, failure[1], reason=failure[0], reach=ctx.out.get("reach"),
                       about=ctx.out["about"], plain=ctx.out["plain"])
    return Outcome(True, actor, verb, params, f"{verb} is possible.", command=cid)


def aimed_at(rnd: Round, actor: str, verb: str | None, params: dict[str, Any]) -> str | None:
    """The one person a command is aimed at (shoot, detain, give), or None."""
    definition = menu(rnd, actor).get(verb) if verb else None
    targets = _targets(params, definition) if definition else []
    return targets[0] if targets else None


def named_in(params: dict[str, Any]) -> list[str]:
    """Every name given in a command's params."""
    return [x for v in params.values() for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]


def _targets(params: dict[str, Any], definition: CommandDef) -> list[str]:
    if definition.aimed is None:
        return []
    value = params.get(definition.aimed)
    return [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and v != EVERYONE]


def describe(world: SocialWorld, definition: CommandDef, actor: str, params: dict[str, Any]) -> str:
    """The deed in words, from the command's `describe` template and the names of its handles."""
    names = {k: world.name_of(v) if isinstance(v, str) else ", ".join(world.name_of(x) for x in v)
             for k, v in params.items()}
    template = definition.describe or "{actor} uses " + definition.name
    try:
        return template.format(actor=world.name_of(actor), **names)
    except KeyError:
        return f"{world.name_of(actor)} uses {definition.name}"


def run(rnd: Round, actor: str, verb: str, params: dict[str, Any], *, facts: list[str] | None = None,
        persuade: bool = False, manner: Manner = Manner.CALM) -> Outcome:
    """Check, then record the deed, apply its effects, run detectors and event rules.

    A deed is recorded in the chronicle before its effects, so the world reads in order: the shot, then
    what it does. A walk is recorded after, once the engine knows how far she went. Speech records itself
    (speech.speak), because only it knows who heard."""
    verdict = check(rnd, actor, verb, params)
    if not verdict.ok:
        rnd.log("verdict", **verdict.summary())
        refused(rnd, actor, verb, verdict)
        return verdict
    assert verdict.command is not None
    definition = rnd.world.commands[verdict.command]
    manner = definition.manner or manner
    ctx = Ctx(rnd=rnd, actor=actor, params=params, facts=list(facts or []), persuade=persuade,
              out={"manner": manner})
    speech = verb == rnd.world.rules.speech_command
    action = Action(actor=actor, verb=verb, params=params, area=area_of(rnd.world, rnd.state, actor),
                    manner=manner, targets=_targets(params, definition), private=speech)
    if not speech and verb != "move":
        record_deed(rnd, action, definition)
        if definition.heard_afar:
            heard_afar(rnd, action, definition.heard_afar)  # the sound is part of the deed, before what it does
    run_effects(ctx, definition.effects)
    verdict.out = {k: v for k, v in ctx.out.items() if k != "manner"}
    rnd.log("verdict", **verdict.summary(), effects=verdict.out, manner=str(manner))
    if speech:
        action.targets = ctx.out.get("listeners") or action.targets
        action.facts, action.shout = ctx.out.get("facts", []), bool(ctx.out.get("shout"))
    if verb == "move" and ctx.out.get("moved"):
        record_deed(rnd, action, definition)
    if verb != "move" or ctx.out.get("moved"):
        detect(rnd, action, definition)
    if rnd.state.ending is None:
        _event_rules(rnd, action)
    return verdict


def refused(rnd: Round, actor: str, verb: str, verdict: Outcome) -> None:
    """A refused command changes nothing; the one who tried knows it failed (the narrator tells her so, and her
    screen lists it from this event, D53.10)."""
    rnd.chronicle.record("refused", f"{rnd.name(actor)} tried to {verb.replace('_', ' ')} but could not: "
                         f"{verdict.message}", witnesses=rnd.chronicle.policy.only(actor), actor=actor,
                         area=area_of(rnd.world, rnd.state, actor), importance="low", command=verb,
                         reason=verdict.reason, message=verdict.message)


def with_manner(text: str, manner: Manner) -> str:
    """A deed as its witnesses saw it (D54): how it was done is part of what was seen, so a deed done in any way
    but calmly says so in the chronicle line every view reads (the NPC turn, the witness call, the narrator)."""
    manner = Manner(manner)
    return text if manner == Manner.CALM else f"{text.rstrip('.')} ({manner.value})."


def record_deed(rnd: Round, action: Action, definition: CommandDef) -> None:
    witnesses = rnd.chronicle.policy.deed(rnd, action.actor, action.targets, action.area, definition.broadcast)
    text = with_manner(describe(rnd.world, definition, action.actor, action.params), action.manner)
    rnd.chronicle.record("did", text, witnesses=witnesses,
                         actor=action.actor, targets=action.targets, area=action.area,
                         importance="low" if action.verb == "move" else "normal", command=action.verb,
                         params=action.params, manner=str(action.manner))


def detect(rnd: Round, action: Action, definition: CommandDef) -> None:
    """Engine-side detectors of everyone who perceived the action in full (D44: the same witnesses the
    chronicle stamped; speech reaches its listeners)."""
    world = rnd.world
    if action.private:
        who = [action.actor, *action.targets]
    else:
        who = list(rnd.chronicle.policy.deed(rnd, action.actor, action.targets, action.area, definition.broadcast))
    rnd.log("perceived", actor=action.actor, command=action.verb, by=who)
    for witness in who:
        if witness in (action.actor, world.player_id) or not rnd.state.characters[witness].alive:
            continue
        appraise(rnd, witness, Detector.EVENT, action.actor, action=action)
        appraise(rnd, witness, Detector.MANNER, action.actor, action=action)
        if witness in action.targets or action.manner != Manner.CALM:
            rnd.witnesses.add(witness)


def heard_afar(rnd: Round, action: Action, template: str) -> None:
    """A loud happening reaches every other room as a sound."""
    text = template.format(area=action.area or "somewhere", actor=rnd.name(action.actor))
    rnd.chronicle.record("notice", text, partial=text, witnesses=rnd.chronicle.policy.afar(rnd, action.area),
                         actor=action.actor, area=action.area, importance="high")
    rnd.log("heard_afar", actor=action.actor, area=action.area, text=text)


def _event_rules(rnd: Round, action: Action) -> None:
    for rule in rnd.world.world_rules:
        if rule.on != "event" or rule.match is None or not matches(rnd, rule.match, action):
            continue
        target = action.targets[0] if action.targets else None
        ctx = Ctx(rnd=rnd, actor=action.actor, params={**action.params, "target": target})
        if requirements_hold(ctx, rule.requires):
            rnd.log("rule", rule=rule.id, actor=action.actor, target=target)
            show_rule(rnd, rule, action.actor, target, action.area)
            run_effects(ctx, rule.then)


def show_rule(rnd: Round, rule: Rule, actor: str | None, target: str | None, area: str | None) -> None:
    """A rule whose outcome can be seen puts it in the chronicle, for everyone in the room (D44): the flinch
    from silver is a thing that happens, not only a belief that appears."""
    if not rule.look:
        return
    text = rule.look.format(actor=rnd.name(actor), target=rnd.name(target))
    rnd.chronicle.record("rule", text, witnesses=rnd.chronicle.policy.room(rnd, area),
                         actor=actor, targets=[target] if target else [], area=area, importance=rule.importance,
                         rule=rule.id)
