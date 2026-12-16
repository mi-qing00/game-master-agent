"""What each kind of item does when used. One handler per ItemEffectType.

To add a new effect (for example healing): add an enum value, an effect model
in gm/models/world.py, and one handler class registered in EFFECTS.
"""

from gm.core.grid import adjacent
from gm.models import PLAYER, GameState, ItemEffectType, NpcDef, NpcState, ReasonCode, Result, World
from gm.tool_engine.perception import can_reference


class EffectHandler:
    def check(self, world: World, state: GameState, item: str, target: str | None) -> Result:
        raise NotImplementedError

    def apply(self, world: World, state: GameState, item: str, target: str | None) -> Result:
        raise NotImplementedError


class TradeHandler(EffectHandler):
    """Give a currency item to an adjacent NPC who sells something for it."""

    @staticmethod
    def _offer(world: World, state: GameState, item: str, target: str) -> str | None:
        definition = world.entities[target]
        stock = state.entities[target]
        assert isinstance(definition, NpcDef) and isinstance(stock, NpcState)
        for sold, price in definition.sells.items():
            if price == item and sold in stock.stock:
                return sold
        return None

    def check(self, world: World, state: GameState, item: str, target: str | None) -> Result:
        if target is None:
            return Result.fail(ReasonCode.INVALID_ITEM_TARGET, f"Who should receive the {item}?")
        if target not in state.entities or not can_reference(state, PLAYER, target):
            return Result.fail(ReasonCode.UNKNOWN_TARGET, f"You don't know of anyone called '{target}'.")
        if not isinstance(world.entities[target], NpcDef):
            return Result.fail(ReasonCode.INVALID_ITEM_TARGET, f"the {target} will not trade.")
        if not adjacent(state.player.pos, state.entities[target].pos):
            return Result.fail(ReasonCode.TARGET_NOT_ADJACENT, f"the {target} is too far away to trade with.")
        if self._offer(world, state, item, target) is None:
            return Result.fail(ReasonCode.INVALID_ITEM_TARGET, f"the {target} has nothing to sell for {item}.")
        return Result.success("Trade is possible.")

    def apply(self, world: World, state: GameState, item: str, target: str | None) -> Result:
        assert target is not None
        sold = self._offer(world, state, item, target)
        assert sold is not None
        state.player.inventory.remove(item)
        state.player.inventory.append(sold)
        state.entities[target].stock.remove(sold)  # type: ignore[union-attr]
        return Result.success(f"Traded {item} to {target} for {sold}.", gave=item, received=sold, target=target)


class EquipHandler(EffectHandler):
    """Hold the item ready. Its attack bonus applies while equipped."""

    def check(self, world: World, state: GameState, item: str, target: str | None) -> Result:
        if target not in (None, PLAYER):
            return Result.fail(ReasonCode.INVALID_ITEM_TARGET, f"the {item} is equipped, not used on the {target}.")
        return Result.success("Equip is possible.")

    def apply(self, world: World, state: GameState, item: str, target: str | None) -> Result:
        already = state.player.equipped == item
        state.player.equipped = item
        message = f"{item} was already equipped." if already else f"Equipped {item}."
        return Result.success(message, equipped=item)


EFFECTS: dict[ItemEffectType, EffectHandler] = {
    ItemEffectType.TRADE: TradeHandler(),
    ItemEffectType.EQUIP: EquipHandler(),
}
