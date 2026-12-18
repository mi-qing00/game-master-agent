"""Layer 4 (engine level): a logged step can be re-run and must match exactly.

This is what the GUI's "Verify replay" button will call. It proves two things:
the engine is deterministic given the recorded dice, and the log is faithful.
"""

import random

from gm.core.dice import Dice
from gm.tool_engine.engine import Game, replay_step

SCRIPT = [
    {"action": "move", "argument": {"to": "merchant"}},
    {"action": "interact", "argument": {"target": "merchant"}},
    {"action": "use_item", "argument": {"item": "gold", "target": "merchant"}},
    {"action": "use_item", "argument": {"item": "sword"}},
    {"action": "move", "argument": {"to": "cave"}},          # illegal: gate closed
    {"action": "move", "argument": {"to": "gate"}},
    {"action": "interact", "argument": {"target": "gate"}},
    {"action": "move", "argument": {"to": "cave"}},
] + [{"action": "attack", "argument": {"target": "goblin"}}] * 6


def play(world, state, seed):
    game = Game(world, state, Dice(random.Random(seed)))
    return [game.act(p) for p in SCRIPT]


def test_every_logged_step_replays_exactly(world, state):
    steps = play(world, state, seed=3)
    assert any(s.monsters for s in steps), "script should include goblin turns"
    for number, step in enumerate(steps):
        assert replay_step(world, step) == [], f"step {number} did not replay"


def test_tampered_log_is_detected(world, state):
    steps = play(world, state, seed=3)
    attack = next(s for s in steps if s.player.proposal["action"] == "attack")
    attack.state_after.player.hp = 99
    assert "state_after differs" in replay_step(world, attack)


def test_tampered_dice_are_detected(world, state):
    steps = play(world, state, seed=3)
    attack = next(s for s in steps if s.player.rolls)
    flipped = 1 if attack.player.rolls[0] >= 8 else 20  # flip hit and miss
    at = sum(len(m.rolls) for m in attack.monsters[: attack.monsters_first])
    attack.player.rolls = [flipped]
    attack.dice[at] = flipped
    assert replay_step(world, attack) != []
