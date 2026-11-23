"""The rules engine: the only code that changes game state.

run_tool   one proposal -> validate, check, apply (on a copy)
observe    the state as the model sees it: names, distances, directions, no coordinates
Game       one session: a player action, then each monster's reply
replay_step  re-run a logged step and report any difference
"""

from typing import Any

from pydantic import ValidationError

from gm.behaviors import BEHAVIORS
from gm.dice import Dice
from gm.grid import Grid, adjacent, compass
from gm.models import (
    PLAYER,
    GameState,
    GateState,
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
from gm.rules import hp_of, hp_tag, player_attack
from gm.tools import TOOLS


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
        return state, Result.fail(ReasonCode.ACTOR_DEFEATED, f"{actor} has been defeated and cannot act.")

    tool = TOOLS.get(proposal.action)
    if tool is None:
        known = ", ".join(TOOLS)
        return state, Result.fail(ReasonCode.UNKNOWN_ACTION, f"Unknown action '{proposal.action}'. Known: {known}.")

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
    """What the model is shown. Deliberately contains no coordinates: the model
    names targets and the engine does all spatial reasoning."""
    grid = Grid(world)
    me = state.player.pos
    nearby = []
    for name, entity in state.entities.items():
        definition = world.entities[name]
        item: dict[str, Any] = {
            "name": name,
            "kind": definition.kind.value,
            "zone": grid.zone_of(entity.pos) or "doorway",
            "direction": compass(me, entity.pos),
            "adjacent": adjacent(me, entity.pos),
        }
        if item["adjacent"]:
            item["distance"] = 0
        else:
            goals = grid.approach_tiles(state, PLAYER, entity.pos)
            path = grid.shortest_path(state, PLAYER, goals)
            if path is not None:
                item["distance"] = len(path)
            else:
                item["distance"] = None
                item["behind_closed_gate"] = (
                    grid.shortest_path(state, PLAYER, goals, gates_open=True) is not None
                )
        if isinstance(entity, GateState):
            item["open"] = entity.open
        elif isinstance(entity, MonsterState):
            assert isinstance(definition, MonsterDef)
            item["hp_tag"] = hp_tag(entity.hp, definition.max_hp).value
        elif isinstance(entity, NpcState):
            assert isinstance(definition, NpcDef)
            item["sells"] = {i: p for i, p in definition.sells.items() if i in entity.stock}
        nearby.append(item)

    return {
        "turn": state.turn,
        "status": status(world, state),
        "zone": grid.zone_of(me) or "doorway",
        "hp": state.player.hp,
        "max_hp": state.player.max_hp,
        "hp_tag": hp_tag(state.player.hp, state.player.max_hp).value,
        "attack": player_attack(world, state),
        "inventory": list(state.player.inventory),
        "equipped": state.player.equipped,
        "zones": list(world.zones),
        "nearby": nearby,
    }


class Game:
    """One play session. Pure: no files, no model. Storage and the agent wrap it."""

    def __init__(self, world: World, state: GameState, dice: Dice | None = None) -> None:
        self.world = world
        self.state = state
        self.dice = dice or Dice()

    def act(self, proposal: dict[str, Any]) -> Step:
        """One player tool call. If it is legal, each living monster replies once."""
        before = self.state.model_copy(deep=True)
        state, result = run_tool(self.world, self.state, PLAYER, proposal, self.dice)
        player_call = ToolCall(actor=PLAYER, proposal=proposal, result=result, rolls=self.dice.take_rolls())

        monster_calls: list[ToolCall] = []
        if result.ok:
            state.turn += 1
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

        self.state = state
        return Step(
            player=player_call,
            monsters=monster_calls,
            state_before=before,
            state_after=state.model_copy(deep=True),
        )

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
    if again.state_after != step.state_after:
        problems.append("state_after differs")
    return problems
