from gm.conditions import holds
from gm.dice import Dice
from gm.grid import adjacent
from gm.models import PLAYER, GameState, GateState, InteractArgs, MonsterDef, NpcDef, ReasonCode, Result, World
from gm.perception import can_reference
from gm.tools.base import Tool


def npc_briefing(world: World, state: GameState, name: str) -> dict:
    """What the model needs to voice an NPC right now: who they are, what is true
    for them at this moment, and what they can actually offer. Facts are filtered
    by their `when` conditions, so the NPC never repeats something out of date."""
    definition = world.entities[name]
    assert isinstance(definition, NpcDef)
    stock = state.entities[name].stock  # type: ignore[union-attr]
    return {
        "persona": definition.persona,
        "facts": [fact.text for fact in definition.facts if holds(state, fact.when, npc=name)],
        "offers": {item: price for item, price in definition.sells.items() if item in stock},
    }


class InteractTool(Tool):
    name = "interact"
    Args = InteractArgs
    guide = (
        '{"target": "gate"} or {"target": "merchant", "say": "what is next?"} : open a gate, '
        "or talk to someone on a neighbouring tile (put the player's words in say)"
    )

    def check(self, world: World, state: GameState, actor: str, args: InteractArgs) -> Result:
        if actor != PLAYER:
            return Result.fail(ReasonCode.UNKNOWN_ACTION, f"{actor} cannot interact.")
        target = args.target
        if target not in state.entities or not can_reference(state, actor, target):
            return Result.fail(ReasonCode.UNKNOWN_TARGET, f"You don't know of any '{target}' here.")
        if isinstance(world.entities[target], MonsterDef):
            return Result.fail(ReasonCode.NOT_INTERACTABLE, f"the {target} will not talk. It wants to fight.")
        entity = state.entities[target]
        if not adjacent(state.player.pos, entity.pos):
            return Result.fail(ReasonCode.TARGET_NOT_ADJACENT, f"the {target} is too far away.")
        if isinstance(entity, GateState) and entity.open:
            return Result.fail(ReasonCode.ALREADY_OPEN, "the gate is already open.")
        return Result.success("Interaction is possible.")

    def apply(self, world: World, state: GameState, actor: str, args: InteractArgs, dice: Dice) -> Result:
        target = args.target
        entity = state.entities[target]
        if isinstance(entity, GateState):
            entity.open = True
            return Result.success("The gate swings open.", target=target, opened=True)
        return Result.success(
            f"You speak with the {target}.",
            target=target,
            player_said=args.say,
            **npc_briefing(world, state, target),
        )
