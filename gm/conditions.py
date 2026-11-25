"""Evaluate `when` conditions from world.json against the current state."""

from gm.models import GameState, GateState, MonsterState, NpcState, When


def holds(state: GameState, when: When, npc: str | None = None) -> bool:
    inventory = state.player.inventory
    checks = []
    if when.player_has_item is not None:
        checks.append(when.player_has_item in inventory)
    if when.player_lacks_item is not None:
        checks.append(when.player_lacks_item not in inventory)
    if when.npc_has_stock is not None:
        stock = state.entities.get(npc) if npc else None
        checks.append(isinstance(stock, NpcState) and when.npc_has_stock in stock.stock)
    if when.entity_alive is not None:
        entity = state.entities.get(when.entity_alive)
        checks.append(isinstance(entity, MonsterState) and entity.hp > 0)
    if when.entity_defeated is not None:
        entity = state.entities.get(when.entity_defeated)
        checks.append(isinstance(entity, MonsterState) and entity.hp <= 0)
    if when.gate_open is not None:
        gate = state.entities.get(when.gate_open)
        checks.append(isinstance(gate, GateState) and gate.open)
    if when.gate_closed is not None:
        gate = state.entities.get(when.gate_closed)
        checks.append(isinstance(gate, GateState) and not gate.open)
    if when.player_knows is not None:
        checks.append(when.player_knows in state.player.known)
    if when.npc_told is not None:
        entity = state.entities.get(npc) if npc else None
        checks.append(isinstance(entity, NpcState) and when.npc_told in entity.told)
    return all(checks)
