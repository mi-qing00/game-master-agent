"""The generic command runner for social worlds (brief C1).

check  read-only: is the command on the actor's menu, are its parameters of the right handle
       types, and do its requirements hold? Returns the first refusal with a reason code.
run    check, then the effects, then perception (who saw it), detectors (event, manner, alarming
       reactions, who must judge it) and the world's event rules.

The same runner serves the player and every NPC: a model never changes state any other way.
"""

from dataclasses import dataclass, field
from typing import Any

from gm.models.social import CommandDef, Detector, HandleType, Manner
from gm.social.conversations import EVERYONE
from gm.social.grid import area_of
from gm.social.primitives import Ctx, first_failure, requirements_hold, run_effects
from gm.social.round import Action, Round, appraise, matches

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
    world = rnd.world
    return next((c for c in world.characters[actor].commands if world.commands[c].name == verb), None)


def _type_failure(rnd: Round, name: str, wanted: HandleType, value: Any) -> tuple[str, str] | None:
    world = rnd.world
    if wanted == HandleType.TEXT:
        return None if isinstance(value, str) else ("malformed_proposal", f"{name} must be words.")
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
    definition = rnd.world.commands[cid]
    extra = set(params) - set(definition.params)
    missing = [p for p in definition.params if p not in params]
    if extra or missing:
        return refuse("malformed_proposal", f"{verb} takes {sorted(definition.params)}"
                      + (f"; missing {missing}" if missing else "") + (f"; unknown {sorted(extra)}" if extra else ""))
    for name, wanted in definition.params.items():
        failure = _type_failure(rnd, name, wanted, params[name])
        if failure:
            return refuse(*failure)
    failure = first_failure(Ctx(rnd=rnd, actor=actor, params=params), definition.requires)
    if failure:
        return refuse(*failure)
    return Outcome(True, actor, verb, params, f"{verb} is possible.", command=cid)


def aimed_at(rnd: Round, actor: str, verb: str | None, params: dict[str, Any]) -> str | None:
    """The one person a command is aimed at (shoot, detain, give), or None."""
    definition = menu(rnd, actor).get(verb) if verb else None
    targets = _targets(params, definition) if definition else []
    return targets[0] if targets else None


def _targets(params: dict[str, Any], definition: CommandDef) -> list[str]:
    if definition.aimed is None:
        return []
    value = params.get(definition.aimed)
    return [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and v != EVERYONE]


def describe(rnd: Round, definition: CommandDef, actor: str, params: dict[str, Any]) -> str:
    names = {k: rnd.name(v) if isinstance(v, str) else ", ".join(rnd.name(x) for x in v) for k, v in params.items()}
    template = definition.describe or "{actor} uses " + definition.name
    try:
        return template.format(actor=rnd.name(actor), **names)
    except KeyError:
        return f"{rnd.name(actor)} uses {definition.name}"


def run(rnd: Round, actor: str, verb: str, params: dict[str, Any], *, facts: list[str] | None = None,
        persuade: bool = False, manner: Manner = Manner.CALM) -> Outcome:
    """Check, then apply effects, perception, detectors and event rules."""
    verdict = check(rnd, actor, verb, params)
    if not verdict.ok:
        rnd.log("verdict", **verdict.summary())
        if actor == rnd.world.player_id:
            rnd.notice("refusal", f"Not done: {verdict.message}")
        return verdict
    assert verdict.command is not None
    definition = rnd.world.commands[verdict.command]
    manner = definition.manner or manner
    ctx = Ctx(rnd=rnd, actor=actor, params=params, facts=list(facts or []), persuade=persuade,
              out={"manner": manner})
    area = area_of(rnd.world, rnd.state, actor)
    run_effects(ctx, definition.effects)
    verdict.out = {k: v for k, v in ctx.out.items() if k != "manner"}
    rnd.log("verdict", **verdict.summary(), effects=verdict.out, manner=str(manner))
    action = Action(actor=actor, verb=verb, params=params, area=area, manner=manner,
                    targets=ctx.out.get("listeners") or _targets(params, definition),
                    facts=ctx.out.get("facts", []), shout=bool(ctx.out.get("shout")),
                    private=verb == rnd.world.rules.speech_command)
    if verb != "move" or ctx.out.get("moved"):
        perceive(rnd, action, definition)
    if definition.heard_afar:
        heard_afar(rnd, action, definition.heard_afar)
    if definition.reply:
        for target in action.targets:
            rnd.request(target, "addressed", describe(rnd, definition, actor, params))
    if rnd.state.ending is None:
        _event_rules(rnd, action)
    return verdict


def perceivers(rnd: Round, action: Action, definition: CommandDef) -> list[str]:
    world, state = rnd.world, rnd.state
    seen = [action.actor, *action.targets]
    if definition.broadcast and not action.private:
        seen += [c for c, s in state.characters.items() if world.characters[c].watchful and s.alive
                 and area_of(world, state, c) == action.area]
    return [c for c in dict.fromkeys(seen) if c in state.characters and state.characters[c].alive]


def perceive(rnd: Round, action: Action, definition: CommandDef) -> None:
    """Deliver the action to everyone who perceives it, and run their engine-side detectors."""
    world = rnd.world
    text = describe(rnd, definition, action.actor, action.params)
    who = perceivers(rnd, action, definition)
    rnd.log("perceived", actor=action.actor, command=action.verb, by=who)
    for witness in who:
        if witness == action.actor:
            continue
        if not action.private:
            rnd.remember(witness, "saw", text)
        if witness == world.player_id:
            continue
        appraise(rnd, witness, Detector.EVENT, action.actor, action=action)
        appraise(rnd, witness, Detector.MANNER, action.actor, action=action)
        if witness in action.targets or action.manner != Manner.CALM:
            rnd.witnesses.setdefault(witness, []).append(f"{text} (manner: {action.manner})")
        for alarm in world.characters[witness].alarming:
            if matches(rnd, alarm, action, witness):
                rnd.request(witness, "reaction", f"saw: {text}")
                break
    if action.actor != world.player_id and not action.private:
        rnd.remember(action.actor, "did", text)


def heard_afar(rnd: Round, action: Action, template: str) -> None:
    """A loud happening reaches every other room as a sound: remembered by all, a notice for the player."""
    world, state = rnd.world, rnd.state
    text = template.format(area=action.area or "somewhere", actor=rnd.name(action.actor))
    for name, me in state.characters.items():
        if not me.alive or area_of(world, state, name) == action.area:
            continue
        rnd.remember(name, "heard", text)
        if name == world.player_id:
            rnd.notice("world", text)
    rnd.log("heard_afar", actor=action.actor, area=action.area, text=text)


def _event_rules(rnd: Round, action: Action) -> None:
    for rule in rnd.world.world_rules:
        if rule.on != "event" or rule.match is None or not matches(rnd, rule.match, action):
            continue
        target = action.targets[0] if action.targets else None
        ctx = Ctx(rnd=rnd, actor=action.actor, params={**action.params, "target": target})
        if requirements_hold(ctx, rule.requires):
            rnd.log("rule", rule=rule.id, actor=action.actor, target=target)
            run_effects(ctx, rule.then)
