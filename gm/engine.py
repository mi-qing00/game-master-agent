"""The rules engine: the only code that changes game state.

run_tool     one proposal -> validate, check, apply (on a copy)
observe      the world as the player's character perceives it: no coordinates, no unseen things
Game         one session: a player action, then each monster's reply, then knowledge, mode and notices
replay_step  re-run a logged step and report any difference
"""

from typing import Any

from pydantic import ValidationError

from gm.behaviors import BEHAVIORS
from gm.conditions import holds
from gm.dice import Dice
from gm.grid import Grid, adjacent, compass
from gm.models import (
    DECLINE,
    PLAYER,
    DeclineArgs,
    GameState,
    GateState,
    Mode,
    MonsterDef,
    MonsterState,
    NpcDef,
    NpcState,
    Proposal,
    ReasonCode,
    Result,
    Step,
    ToolCall,
    World,
)
from gm.modes import compute_mode
from gm.notices import step_notices
from gm.perception import monster_condition, refresh_knowledge, visible_entities
from gm.rules import hp_of, hp_tag, player_attack
from gm.tools import TOOLS
from gm.witness import deliver, events_from_call, record_speech

DECLINE_TEXT = {
    "impossible": "you can't do that: {request}.",
    "not_in_world": "that doesn't exist here: {request}.",
    "unclear": "the game master didn't understand: {request}.",
}


def run_tool(
    world: World, state: GameState, actor: str, raw: dict[str, Any], dice: Dice
) -> tuple[GameState, Result]:
    """Run one proposal. Returns (new_state, result).

    On any rejection the original state object is returned untouched.
    On success a modified deep copy is returned.
    """
    try:
        proposal = Proposal.model_validate(raw)
    except ValidationError as exc:
        problem = exc.errors()[0]["msg"]
        return state, Result.fail(ReasonCode.MALFORMED_PROPOSAL, f"Proposal must be {{action, argument}}: {problem}")

    hp = hp_of(world, state, actor)
    if hp is not None and hp[0] <= 0:
        return state, Result.fail(ReasonCode.ACTOR_DEFEATED, f"the {actor} has been defeated and cannot act.")
    if state.mode == Mode.ENDED:
        return state, Result.fail(ReasonCode.GAME_OVER, "the adventure is over.")

    tool = TOOLS.get(proposal.action)
    if tool is None:
        known = ", ".join(TOOLS)
        return state, Result.fail(ReasonCode.UNKNOWN_ACTION, f"there is no action '{proposal.action}'. Known: {known}.")

    args, problem = tool.validate(proposal.argument)
    if args is None:
        return state, Result.fail(ReasonCode.MALFORMED_PROPOSAL, f"Bad argument for {tool.name}: {problem}")

    verdict = tool.check(world, state, actor, args)
    if not verdict.ok:
        return state, verdict

    work = state.model_copy(deep=True)
    return work, tool.apply(world, work, actor, args, dice)


def status(world: World, state: GameState) -> str:
    if state.player.hp <= 0:
        return "lost"
    monsters = [e for e in state.entities.values() if isinstance(e, MonsterState)]
    if monsters and all(m.hp <= 0 for m in monsters):
        return "won"
    return "playing"


def observe(world: World, state: GameState) -> dict[str, Any]:
    """What the model is shown: the character's perception, never the whole world.

    No coordinates (the engine does all spatial reasoning), nothing the player
    has not seen, and no monster HP numbers.
    """
    grid = Grid(world)
    me = state.player.pos
    visible = visible_entities(world, state)
    nearby = []
    for name in state.player.known:
        entity = state.entities[name]
        definition = world.entities[name]
        item: dict[str, Any] = {"name": name, "kind": definition.kind.value, "visible": name in visible}
        if not item["visible"]:
            item["note"] = "out of sight; you saw it earlier"
            nearby.append(item)
            continue
        item["zone"] = grid.zone_of(entity.pos) or "doorway"
        item["direction"] = compass(me, entity.pos)
        item["adjacent"] = adjacent(me, entity.pos)
        if item["adjacent"]:
            item["distance"] = 0
        else:
            goals = grid.approach_tiles(state, PLAYER, entity.pos)
            path = grid.shortest_path(state, PLAYER, goals)
            item["distance"] = len(path) if path is not None else None
        if isinstance(entity, GateState):
            item["open"] = entity.open
        elif isinstance(entity, MonsterState):
            assert isinstance(definition, MonsterDef)
            item["condition"] = monster_condition(entity.hp, definition.max_hp).value
        elif isinstance(entity, NpcState):
            assert isinstance(definition, NpcDef)
            item["offers"] = {i: p for i, p in definition.sells.items() if i in entity.stock}
            item["met"] = any(m.kind == "said" for m in entity.memory)
            if item["met"]:
                item["called"] = definition.display_name
            item["topics"] = world.topics_of(name)
        nearby.append(item)

    zone = grid.zone_of(me)
    hints = [h.text for h in world.hints if (h.zone is None or h.zone == zone) and holds(state, h.when)]
    return {
        "turn": state.turn,
        "mode": state.mode.value,
        "status": status(world, state),
        "zone": zone or "doorway",
        "hp": state.player.hp,
        "max_hp": state.player.max_hp,
        "hp_tag": hp_tag(state.player.hp, state.player.max_hp).value,
        "attack": player_attack(world, state),
        "wielding": state.player.equipped or "bare hands",
        "talking_to": state.talking_to,
        "inventory": list(state.player.inventory),
        "equipped": state.player.equipped,
        "zones": list(world.zones),
        "nearby": nearby,
        "atmosphere": hints,
    }


class Game:
    """One play session. Pure: no files, no model. Storage and the agent wrap it."""

    def __init__(self, world: World, state: GameState, dice: Dice | None = None) -> None:
        self.world = world
        self.state = state
        self.dice = dice or Dice()
        # Keep derived bookkeeping consistent with the map (matters for hand-edited states).
        refresh_knowledge(world, self.state)
        self.state.mode = compute_mode(world, self.state)

    def act(self, proposal: dict[str, Any]) -> Step:
        """One player tool call. If it is legal, each living monster replies once.
        Then knowledge, mode and notices are updated from the result."""
        before = self.state.model_copy(deep=True)
        if isinstance(proposal, dict) and proposal.get("action") == DECLINE:
            state, result = self.state, self._decline(proposal)
        else:
            state, result = run_tool(self.world, self.state, PLAYER, proposal, self.dice)
        player_call = ToolCall(actor=PLAYER, proposal=proposal, result=result, rolls=self.dice.take_rolls())

        monster_calls: list[ToolCall] = []
        if result.ok:
            state.turn += 1
            refresh_knowledge(self.world, state)
            for name, definition in self.world.entities.items():
                if not isinstance(definition, MonsterDef):
                    continue
                monster_proposal = BEHAVIORS[definition.behavior](self.world, state, name)
                if monster_proposal is None:
                    continue
                state, monster_result = run_tool(self.world, state, name, monster_proposal, self.dice)
                monster_calls.append(
                    ToolCall(actor=name, proposal=monster_proposal, result=monster_result, rolls=self.dice.take_rolls())
                )
            refresh_knowledge(self.world, state)
            state.mode = compute_mode(self.world, state)
            self._update_focus(state, player_call)

        notices = step_notices(self.world, before, state, player_call, monster_calls)
        events = [e for call in [player_call, *monster_calls] for e in events_from_call(self.world, state, call)]
        if result.ok:
            deliver(self.world, state, events, notices)

        self.state = state
        return Step(
            player=player_call,
            monsters=monster_calls,
            notices=notices,
            events=events,
            state_before=before,
            state_after=state.model_copy(deep=True),
        )

    def _update_focus(self, state: GameState, call: ToolCall) -> None:
        """Talking to an NPC starts a conversation; walking away or fighting ends it."""
        if call.proposal.get("action") == "interact" and "briefing" in call.result.data:
            state.talking_to = call.result.data["target"]
        elif state.talking_to is not None:
            partner = state.entities[state.talking_to]
            if state.mode != Mode.EXPLORATION or not adjacent(state.player.pos, partner.pos):
                state.talking_to = None

    def record_speech(self, npc: str, line: str, fact_ids: list[str]) -> None:
        """Store an NPC's spoken line in its memory and the journal; mark shared facts as told."""
        record_speech(self.world, self.state, npc, line, fact_ids)

    @staticmethod
    def _decline(proposal: dict[str, Any]) -> Result:
        """The model refuses a request no tool covers. Logged like any refusal; changes nothing."""
        try:
            args = DeclineArgs.model_validate(proposal.get("argument", {}))
        except ValidationError as exc:
            return Result.fail(ReasonCode.MALFORMED_PROPOSAL, f"Bad argument for decline: {exc.errors()[0]['msg']}")
        text = DECLINE_TEXT[args.reason.value].format(request=args.request)
        return Result.fail(ReasonCode.DECLINED, text, decline_reason=args.reason.value, request=args.request)

    def observe(self) -> dict[str, Any]:
        return observe(self.world, self.state)


def replay_step(world: World, step: Step) -> list[str]:
    """Re-run a logged step from its state_before with its recorded dice.

    Returns a list of differences; an empty list means the log is faithful.
    """
    rolls = list(step.player.rolls) + [r for call in step.monsters for r in call.rolls]
    game = Game(world, step.state_before.model_copy(deep=True), Dice(scripted=rolls))
    try:
        again = game.act(step.player.proposal)
    except Exception as exc:  # a replay must report, not crash
        return [f"replay raised {type(exc).__name__}: {exc}"]

    problems = []
    if again.player.result != step.player.result:
        problems.append("player result differs")
    if [c.proposal for c in again.monsters] != [c.proposal for c in step.monsters]:
        problems.append("monster proposals differ")
    if [c.result for c in again.monsters] != [c.result for c in step.monsters]:
        problems.append("monster results differ")
    if again.notices != step.notices:
        problems.append("notices differ")
    if again.state_after != step.state_after:
        problems.append("state_after differs")
    return problems
