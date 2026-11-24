"""The mode state machine. The engine sets the mode after every action; the
agent loop reads it to decide how many tools the model may call."""

from gm.grid import Grid, adjacent
from gm.models import GameState, Mode, MonsterDef, MonsterState, World


def compute_mode(world: World, state: GameState) -> Mode:
    monsters = {n: e for n, e in state.entities.items() if isinstance(e, MonsterState)}
    if state.player.hp <= 0 or (monsters and all(m.hp <= 0 for m in monsters.values())):
        return Mode.ENDED
    player_zone = Grid(world).zone_of(state.player.pos)
    for name, monster in monsters.items():
        definition = world.entities[name]
        assert isinstance(definition, MonsterDef)
        if monster.hp <= 0 or name not in state.player.known:
            continue
        if adjacent(monster.pos, state.player.pos) or player_zone == definition.home_zone:
            return Mode.COMBAT
    return Mode.EXPLORATION


def tool_budget(mode: Mode, exploration_budget: int) -> int:
    """How many tool calls one player message may use in this mode."""
    if mode == Mode.COMBAT:
        return 1
    if mode == Mode.ENDED:
        return 0
    return exploration_budget
