from gm.core.dice import Dice
from gm.core.grid import actor_pos, adjacent
from gm.models import PLAYER, AttackArgs, GameState, MonsterDef, ReasonCode, Result, World
from gm.tool_engine.perception import can_reference, monster_condition
from gm.tool_engine.rules import attack_of, hits_on, hp_of, hp_tag
from gm.tool_engine.tools.base import Tool


class AttackTool(Tool):
    name = "attack"
    Args = AttackArgs
    guide = "Attack someone on a neighbouring tile. The engine rolls the dice and refuses illegal targets."
    use_when = "The player attacks anyone, even someone friendly: call it and let the engine refuse."
    avoid_when = "The target is not adjacent yet (move first, outside combat)."
    examples = [({"target": "goblin"}, 'player: "attack it"')]

    @staticmethod
    def _is_hostile_pair(world: World, actor: str, target: str) -> bool:
        actor_is_monster = isinstance(world.entities.get(actor), MonsterDef)
        target_is_monster = isinstance(world.entities.get(target), MonsterDef)
        if actor == PLAYER:
            return target_is_monster
        return actor_is_monster and target == PLAYER

    def check(self, world: World, state: GameState, actor: str, args: AttackArgs) -> Result:
        target = args.target
        if target != PLAYER and (target not in state.entities or not can_reference(state, actor, target)):
            if target in state.player.heard_of:
                return Result.fail(ReasonCode.UNKNOWN_TARGET, f"you have heard of the {target} but have not seen it; "
                                   f"it is said to be in the {state.player.heard_of[target]}.")
            return Result.fail(ReasonCode.UNKNOWN_TARGET, f"You don't know of any '{target}' to attack.")
        if target == actor or not self._is_hostile_pair(world, actor, target):
            message = f"the {target} is not hostile, so you will not attack them."
            return Result.fail(ReasonCode.TARGET_NOT_HOSTILE, message)
        hp = hp_of(world, state, target)
        assert hp is not None
        if hp[0] <= 0:
            return Result.fail(ReasonCode.TARGET_DEFEATED, f"the {target} is already defeated.")
        if not adjacent(actor_pos(state, actor), actor_pos(state, target)):
            return Result.fail(ReasonCode.TARGET_NOT_ADJACENT, f"the {target} is too far away to attack.")
        return Result.success("Attack is possible.")

    def apply(self, world: World, state: GameState, actor: str, args: AttackArgs, dice: Dice) -> Result:
        target = args.target
        roll = dice.roll(world.rules.hit_die)
        needed = hits_on(world, actor)
        hit = roll >= needed
        damage = attack_of(world, state, actor) if hit else 0

        quality = self.describe_roll(roll, needed, world.rules.hit_die, hit)

        if target == PLAYER:
            state.player.hp = max(0, state.player.hp - damage)
            new_hp, max_hp = state.player.hp, state.player.max_hp
            # The player knows their own health in numbers.
            target_state = {"target_hp": new_hp, "target_hp_tag": hp_tag(new_hp, max_hp)}
        else:
            entity = state.entities[target]
            entity.hp = max(0, entity.hp - damage)  # type: ignore[union-attr]
            new_hp, max_hp = hp_of(world, state, target)  # type: ignore[misc]
            # Monster health stays hidden, as at a real table: only how hurt it looks.
            target_state = {"target_condition": monster_condition(new_hp, max_hp)}

        verb = f"hit {target} for {damage}" if hit else f"missed {target}"
        message = f"{actor} rolled {roll} (needed {needed}): {quality}, {verb}."
        return Result.success(
            message,
            roll=roll,
            needed=needed,
            hit=hit,
            quality=quality,
            damage=damage,
            target=target,
            defeated=new_hp <= 0,
            **target_state,
        )

    @staticmethod
    def describe_roll(roll: int, needed: int, die: int, hit: bool) -> str:
        """A qualitative beat for the narrator, so a fight reads as more than numbers."""
        if hit:
            if roll == die:
                return "a perfect strike"
            return "a solid hit" if roll >= needed + 6 else "a glancing hit"
        if roll == 1:
            return "a clumsy fumble"
        return "a near miss" if roll >= needed - 3 else "a clean miss"
