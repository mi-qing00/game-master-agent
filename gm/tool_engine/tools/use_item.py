from gm.core.dice import Dice
from gm.models import PLAYER, GameState, ReasonCode, Result, UseItemArgs, World
from gm.tool_engine.effects import EFFECTS
from gm.tool_engine.rules import player_attack
from gm.tool_engine.tools.base import Tool


class UseItemTool(Tool):
    name = "use_item"
    Args = UseItemArgs
    guide = "Use a carried item on someone next to you, or on yourself. What happens depends on the item."
    use_when = "A command to buy, give, pay, trade, equip, draw or use an item."
    avoid_when = "The player only shows, mentions or asks about an item (that is speech: use interact)."
    examples = [
        ({"item": "gold", "target": "merchant"}, 'player: "pay the merchant for the blade"'),
        ({"item": "sword"}, 'player: "ready my weapon"'),
    ]

    def check(self, world: World, state: GameState, actor: str, args: UseItemArgs) -> Result:
        if actor != PLAYER:
            return Result.fail(ReasonCode.UNKNOWN_ACTION, f"{actor} cannot use items.")
        if args.item not in state.player.inventory:
            return Result.fail(ReasonCode.ITEM_NOT_IN_INVENTORY, f"You are not carrying {args.item}.")
        effect = world.items[args.item].effect
        return EFFECTS[effect.type].check(world, state, args.item, args.target)

    def apply(self, world: World, state: GameState, actor: str, args: UseItemArgs, dice: Dice) -> Result:
        effect = world.items[args.item].effect
        result = EFFECTS[effect.type].apply(world, state, args.item, args.target)
        result.data.update(inventory=list(state.player.inventory), attack=player_attack(world, state))
        return result
