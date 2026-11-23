from gm.dice import Dice
from gm.grid import actor_pos, adjacent
from gm.models import PLAYER, AttackArgs, GameState, MonsterDef, ReasonCode, Result, World
from gm.rules import attack_of, hits_on, hp_of, hp_tag
from gm.tools.base import Tool


class AttackTool(Tool):
    name = "attack"
    Args = AttackArgs
    guide = '{"target": "goblin"} : attack a hostile creature standing on a neighbouring tile'

    @staticmethod
    def _is_hostile_pair(world: World, actor: str, target: str) -> bool:
        actor_is_monster = isinstance(world.entities.get(actor), MonsterDef)
        target_is_monster = isinstance(world.entities.get(target), MonsterDef)
        if actor == PLAYER:
            return target_is_monster
        return actor_is_monster and target == PLAYER

    def check(self, world: World, state: GameState, actor: str, args: AttackArgs) -> Result:
        target = args.target
        if target != PLAYER and target not in state.entities:
            return Result.fail(ReasonCode.UNKNOWN_TARGET, f"There is no '{target}' here to attack.")
        if target == actor or not self._is_hostile_pair(world, actor, target):
            return Result.fail(ReasonCode.TARGET_NOT_HOSTILE, f"{target} is not an enemy.")
        hp = hp_of(world, state, target)
        assert hp is not None
        if hp[0] <= 0:
            return Result.fail(ReasonCode.TARGET_DEFEATED, f"{target} is already defeated.")
        if not adjacent(actor_pos(state, actor), actor_pos(state, target)):
            return Result.fail(ReasonCode.TARGET_NOT_ADJACENT, f"{target} is too far away to attack.")
        return Result.success("Attack is possible.")

    def apply(self, world: World, state: GameState, actor: str, args: AttackArgs, dice: Dice) -> Result:
        target = args.target
        roll = dice.roll(world.rules.hit_die)
        needed = hits_on(world, actor)
        hit = roll >= needed
        damage = attack_of(world, state, actor) if hit else 0

        if target == PLAYER:
            state.player.hp = max(0, state.player.hp - damage)
            new_hp, max_hp = state.player.hp, state.player.max_hp
        else:
            entity = state.entities[target]
            entity.hp = max(0, entity.hp - damage)  # type: ignore[union-attr]
            new_hp, max_hp = hp_of(world, state, target)  # type: ignore[misc]

        if hit:
            message = f"{actor} rolled {roll} (needed {needed}) and hit {target} for {damage}."
        else:
            message = f"{actor} rolled {roll} (needed {needed}) and missed {target}."
        return Result.success(
            message,
            roll=roll,
            needed=needed,
            hit=hit,
            damage=damage,
            target=target,
            target_hp=new_hp,
            target_hp_tag=hp_tag(new_hp, max_hp),
            defeated=new_hp <= 0,
        )
