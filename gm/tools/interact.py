from gm.dice import Dice
from gm.grid import adjacent
from gm.models import PLAYER, GameState, GateState, InteractArgs, MonsterDef, NpcDef, ReasonCode, Result, World
from gm.tools.base import Tool


class InteractTool(Tool):
    name = "interact"
    Args = InteractArgs
    guide = '{"target": "gate"} : open a gate, or talk to a person, standing on a neighbouring tile'

    def check(self, world: World, state: GameState, actor: str, args: InteractArgs) -> Result:
        if actor != PLAYER:
            return Result.fail(ReasonCode.UNKNOWN_ACTION, f"{actor} cannot interact.")
        target = args.target
        if target not in state.entities:
            return Result.fail(ReasonCode.UNKNOWN_TARGET, f"There is no '{target}' here.")
        if isinstance(world.entities[target], MonsterDef):
            return Result.fail(ReasonCode.NOT_INTERACTABLE, f"{target} will not talk. It wants to fight.")
        entity = state.entities[target]
        if not adjacent(state.player.pos, entity.pos):
            return Result.fail(ReasonCode.TARGET_NOT_ADJACENT, f"{target} is too far away.")
        if isinstance(entity, GateState) and entity.open:
            return Result.fail(ReasonCode.ALREADY_OPEN, "The gate is already open.")
        return Result.success("Interaction is possible.")

    def apply(self, world: World, state: GameState, actor: str, args: InteractArgs, dice: Dice) -> Result:
        target = args.target
        entity = state.entities[target]
        if isinstance(entity, GateState):
            entity.open = True
            return Result.success("The gate swings open.", target=target, opened=True)
        definition = world.entities[target]
        assert isinstance(definition, NpcDef)
        return Result.success(
            f"{target} speaks.",
            target=target,
            dialogue=definition.dialogue,
            sells={item: price for item, price in definition.sells.items() if item in entity.stock},  # type: ignore[union-attr]
        )
