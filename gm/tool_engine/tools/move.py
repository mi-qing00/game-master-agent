from dataclasses import dataclass

from gm.core.dice import Dice
from gm.core.grid import Grid, actor_pos, adjacent
from gm.models import PLAYER, GameState, MonsterDef, MoveArgs, Pos, ReasonCode, Result, World
from gm.models.enums import DIRECTION_DELTAS
from gm.tool_engine.perception import can_reference
from gm.tool_engine.rules import speed_of
from gm.tool_engine.tools.base import Tool


@dataclass
class Plan:
    path: list[Pos]
    arrived: bool


class MoveTool(Tool):
    name = "move"
    Args = MoveArgs
    guide = "Walk towards a known entity or a zone (the engine finds the path and stops next to it), or in a direction."
    use_when = "The player goes somewhere, or must get next to something before acting on it."
    avoid_when = "The player is already next to the target."
    examples = [
        ({"to": "merchant"}, 'player: "go see the merchant"'),
        ({"to": "cave"}, 'player: "head into the cave"'),
        ({"direction": "north", "steps": 1}, 'player: "take a step north"'),
    ]

    def _plan(self, world: World, state: GameState, actor: str, args: MoveArgs) -> Plan | Result:
        grid = Grid(world)
        speed = speed_of(world, actor)
        start = actor_pos(state, actor)
        # Monsters never leave their home zone.
        definition = world.entities.get(actor)
        zone_limit = definition.home_zone if isinstance(definition, MonsterDef) else None

        if args.direction is not None:
            dx, dy = DIRECTION_DELTAS[args.direction]
            wanted = min(args.steps or speed, speed)
            blocked = grid.occupied(state, actor)
            path: list[Pos] = []
            here = start
            for _ in range(wanted):
                nxt = (here[0] + dx, here[1] + dy)
                if not grid.passable(nxt, blocked, zone_limit):
                    break
                path.append(nxt)
                here = nxt
            if not path:
                nxt = (start[0] + dx, start[1] + dy)
                if grid.closed_gate_at(state, nxt):
                    return Result.fail(ReasonCode.GATE_CLOSED, f"the gate to the {args.direction} is closed.")
                return Result.fail(ReasonCode.TILE_BLOCKED, f"something blocks the way {args.direction}.")
            return Plan(path=path, arrived=len(path) == wanted)

        target = args.to
        assert target is not None
        if target == PLAYER and actor != PLAYER:
            target_pos = state.player.pos
            goals = grid.approach_tiles(state, actor, target_pos)
            if adjacent(start, target_pos):
                return Plan(path=[], arrived=True)
        elif target in state.entities and target != actor and can_reference(state, actor, target):
            target_pos = state.entities[target].pos
            if adjacent(start, target_pos):
                return Plan(path=[], arrived=True)
            goals = grid.approach_tiles(state, actor, target_pos)
        elif target in world.zones:
            if grid.zone_of(start) == target:
                return Plan(path=[], arrived=True)
            goals = set(grid.zone_tiles(target))
        elif actor == PLAYER and target in state.player.heard_of:
            # Heard of, not seen: head for where it is said to be. The engine, not the model, finds the way.
            zone = state.player.heard_of[target]
            if zone not in world.zones:
                return Result.fail(ReasonCode.UNKNOWN_TARGET, f"you have heard of the {target}, but not where it is.")
            if grid.zone_of(start) == zone:
                return Plan(path=[], arrived=True)
            goals = set(grid.zone_tiles(zone))
            target = f"{zone}, where the {target} is said to be"
        else:
            return Result.fail(ReasonCode.UNKNOWN_TARGET, f"You don't know of any '{target}' to move towards.")

        path = grid.shortest_path(state, actor, goals, zone=zone_limit)
        if path is None:
            if grid.shortest_path(state, actor, goals, gates_open=True, zone=zone_limit) is not None:
                return Result.fail(ReasonCode.GATE_CLOSED, f"the way to the {target} is shut by a closed gate.")
            return Result.fail(ReasonCode.NO_PATH, f"there is no way to reach the {target}.")
        return Plan(path=path[:speed], arrived=len(path) <= speed)

    def check(self, world: World, state: GameState, actor: str, args: MoveArgs) -> Result:
        plan = self._plan(world, state, actor, args)
        if isinstance(plan, Result):
            return plan
        return Result.success("Move is possible.")

    def apply(self, world: World, state: GameState, actor: str, args: MoveArgs, dice: Dice) -> Result:
        plan = self._plan(world, state, actor, args)
        assert isinstance(plan, Plan), "apply called without a passing check"
        grid = Grid(world)
        start = actor_pos(state, actor)
        end = plan.path[-1] if plan.path else start
        if actor == PLAYER:
            state.player.pos = end
        else:
            state.entities[actor].pos = end
        where = args.to or args.direction
        steps = len(plan.path)
        message = (
            f"{actor} moved {steps} tile{'' if steps == 1 else 's'} towards {where}"
            + (" and arrived." if plan.arrived else " and is still on the way.")
        )
        return Result.success(
            message,
            start=list(start),
            end=list(end),
            path=[list(p) for p in plan.path],
            steps=len(plan.path),
            arrived=plan.arrived,
            zone=grid.zone_of(end),
        )
