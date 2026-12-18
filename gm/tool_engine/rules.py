"""Derived values. These are computed from state on every read and never stored,
so there is exactly one source of truth for each."""

from gm.models import PLAYER, EquipEffect, GameState, HpTag, MonsterDef, World


def hp_tag(hp: int, max_hp: int) -> HpTag:
    if hp <= 0:
        return HpTag.DEFEATED
    if hp * 2 <= max_hp:
        return HpTag.BLOODIED
    return HpTag.HEALTHY


def player_attack(world: World, state: GameState) -> int:
    bonus = 0
    if state.player.equipped is not None:
        effect = world.items[state.player.equipped].effect
        if isinstance(effect, EquipEffect):
            bonus = effect.attack_bonus
    return state.player.base_attack + bonus


def attack_of(world: World, state: GameState, actor: str) -> int:
    if actor == PLAYER:
        return player_attack(world, state)
    definition = world.entities[actor]
    assert isinstance(definition, MonsterDef)
    return definition.attack


def speed_of(world: World, actor: str) -> int:
    if actor == PLAYER:
        return world.player_start.speed
    definition = world.entities[actor]
    assert isinstance(definition, MonsterDef)
    return definition.speed


def hits_on(world: World, actor: str) -> int:
    return world.rules.player_hits_on if actor == PLAYER else world.rules.monster_hits_on


def hp_of(world: World, state: GameState, name: str) -> tuple[int, int] | None:
    """(hp, max_hp) for the player or a monster; None for things without health."""
    if name == PLAYER:
        return state.player.hp, state.player.max_hp
    definition = world.entities.get(name)
    if isinstance(definition, MonsterDef):
        return state.entities[name].hp, definition.max_hp  # type: ignore[union-attr]
    return None
