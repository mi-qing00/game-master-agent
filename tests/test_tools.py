"""Layer 1b: rules are enforced by Python, not by the model.

The core guarantee: every illegal proposal is rejected with a specific reason
code and leaves the state exactly as it was. The table below has one case for
each reason code the player can trigger.
"""

import pytest

from gm.models import ReasonCode, World
from gm.rules import player_attack
from gm.storage import new_state
from tests.conftest import (
    CAVE_SIDE_OF_GATE,
    NEXT_TO_GOBLIN,
    NEXT_TO_MERCHANT,
    START,
    VILLAGE_SIDE_OF_GATE,
    make_game,
    move_to,
)


def boxed_in(s):
    # Player in the top-left corner, merchant and goblin blocking both exits.
    move_to(s, "player", (1, 1))
    move_to(s, "merchant", (2, 1))
    move_to(s, "goblin", (1, 2))


def open_gate_next_to_it(s):
    s.entities["gate"].open = True
    move_to(s, "player", VILLAGE_SIDE_OF_GATE)


def dead_goblin_adjacent(s):
    s.entities["goblin"].hp = 0
    move_to(s, "player", NEXT_TO_GOBLIN)


def gate_open(s):
    s.entities["gate"].open = True


def player_defeated(s):
    s.player.hp = 0


ILLEGAL_CASES = [
    # (id, setup, proposal, expected reason)
    ("missing-action", None, {"argument": {}}, ReasonCode.MALFORMED_PROPOSAL),
    ("move-both-forms", None, {"action": "move", "argument": {"to": "gate", "direction": "east"}}, ReasonCode.MALFORMED_PROPOSAL),
    ("attack-no-target", None, {"action": "attack", "argument": {}}, ReasonCode.MALFORMED_PROPOSAL),
    ("unknown-action", None, {"action": "fly", "argument": {}}, ReasonCode.UNKNOWN_ACTION),
    ("set-hp-attempt", None, {"action": "set_hp", "argument": {"hp": 100}}, ReasonCode.UNKNOWN_ACTION),
    ("unknown-target", None, {"action": "move", "argument": {"to": "dragon"}}, ReasonCode.UNKNOWN_TARGET),
    ("cave-through-closed-gate", None, {"action": "move", "argument": {"to": "cave"}}, ReasonCode.GATE_CLOSED),
    ("walk-east-into-gate", lambda s: move_to(s, "player", VILLAGE_SIDE_OF_GATE),
     {"action": "move", "argument": {"direction": "east"}}, ReasonCode.GATE_CLOSED),
    ("boxed-in", boxed_in, {"action": "move", "argument": {"to": "cave"}}, ReasonCode.NO_PATH),
    ("walk-into-wall", None, {"action": "move", "argument": {"direction": "west"}}, ReasonCode.TILE_BLOCKED),
    ("attack-unseen-goblin", None, {"action": "attack", "argument": {"target": "goblin"}}, ReasonCode.UNKNOWN_TARGET),
    ("walk-to-unseen-goblin", None, {"action": "move", "argument": {"to": "goblin"}}, ReasonCode.UNKNOWN_TARGET),
    ("attack-from-far", gate_open, {"action": "attack", "argument": {"target": "goblin"}}, ReasonCode.TARGET_NOT_ADJACENT),
    ("trade-from-far", None, {"action": "use_item", "argument": {"item": "gold", "target": "merchant"}}, ReasonCode.TARGET_NOT_ADJACENT),
    ("talk-from-far", None, {"action": "interact", "argument": {"target": "merchant"}}, ReasonCode.TARGET_NOT_ADJACENT),
    ("attack-merchant", lambda s: move_to(s, "player", NEXT_TO_MERCHANT),
     {"action": "attack", "argument": {"target": "merchant"}}, ReasonCode.TARGET_NOT_HOSTILE),
    ("act-after-victory", dead_goblin_adjacent, {"action": "attack", "argument": {"target": "goblin"}}, ReasonCode.GAME_OVER),
    ("unknown-decline-reason", None, {"action": "decline", "argument": {"reason": "bored", "request": "x"}}, ReasonCode.MALFORMED_PROPOSAL),
    ("decline-potion", None, {"action": "decline", "argument": {"reason": "not_in_world", "request": "drink a potion"}}, ReasonCode.DECLINED),
    ("talk-to-goblin", lambda s: move_to(s, "player", NEXT_TO_GOBLIN),
     {"action": "interact", "argument": {"target": "goblin"}}, ReasonCode.NOT_INTERACTABLE),
    ("open-open-gate", open_gate_next_to_it, {"action": "interact", "argument": {"target": "gate"}}, ReasonCode.ALREADY_OPEN),
    ("use-missing-item", None, {"action": "use_item", "argument": {"item": "sword"}}, ReasonCode.ITEM_NOT_IN_INVENTORY),
    ("equip-gold", None, {"action": "use_item", "argument": {"item": "gold"}}, ReasonCode.INVALID_ITEM_TARGET),
    ("pay-the-goblin", lambda s: move_to(s, "player", NEXT_TO_GOBLIN),
     {"action": "use_item", "argument": {"item": "gold", "target": "goblin"}}, ReasonCode.INVALID_ITEM_TARGET),
    ("act-while-defeated", player_defeated, {"action": "move", "argument": {"to": "merchant"}}, ReasonCode.ACTOR_DEFEATED),
]


@pytest.mark.parametrize("setup, proposal, reason", [c[1:] for c in ILLEGAL_CASES], ids=[c[0] for c in ILLEGAL_CASES])
def test_illegal_proposal_is_rejected_and_changes_nothing(world, state, setup, proposal, reason):
    if setup:
        setup(state)
    game = make_game(world, state, rolls=[20, 20, 20])
    before = game.state.model_copy(deep=True)  # after the engine has updated knowledge and mode

    step = game.act(proposal)

    assert step.player.result.ok is False
    assert step.player.result.reason == reason
    assert game.state == before, "an illegal action changed the state"
    assert step.state_after == step.state_before
    assert step.monsters == [], "monsters must not act after an illegal action"
    assert step.player.rolls == [], "no dice are rolled for an illegal action"
    assert step.notices and step.notices[0].kind == "refusal", "the player must be told why"


def test_attacking_a_defeated_monster_is_refused(world_data):
    """Needs a second monster, otherwise the game is already over."""
    world_data["entities"]["rat"] = {**world_data["entities"]["goblin"], "pos": [9, 3]}
    world = World.model_validate(world_data)
    state = new_state(world, "test")
    state.entities["rat"].hp = 0
    move_to(state, "player", (9, 2))
    game = make_game(world, state)
    step = game.act({"action": "attack", "argument": {"target": "rat"}})
    assert step.player.result.reason == ReasonCode.TARGET_DEFEATED


def test_every_player_reason_code_has_a_case():
    covered = {case[3] for case in ILLEGAL_CASES} | {ReasonCode.TARGET_DEFEATED}
    assert covered == set(ReasonCode)


# ---------------------------------------------------------------- legal actions


def test_trade_swaps_gold_for_sword(world, state):
    move_to(state, "player", NEXT_TO_MERCHANT)
    step = make_game(world, state).act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    assert step.player.result.ok
    assert step.state_after.player.inventory == ["sword"]
    assert step.state_after.entities["merchant"].stock == []


def test_second_trade_fails_because_gold_is_gone(world, state):
    move_to(state, "player", NEXT_TO_MERCHANT)
    game = make_game(world, state)
    game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    step = game.act({"action": "use_item", "argument": {"item": "gold", "target": "merchant"}})
    assert step.player.result.reason == ReasonCode.ITEM_NOT_IN_INVENTORY


def test_equipping_sword_raises_derived_attack_from_1_to_3(world, state):
    state.player.inventory = ["sword"]
    assert player_attack(world, state) == 1
    game = make_game(world, state)
    game.act({"action": "use_item", "argument": {"item": "sword"}})
    assert game.state.player.equipped == "sword"
    assert player_attack(world, game.state) == 3


def test_interacting_with_gate_opens_it(world, state):
    move_to(state, "player", VILLAGE_SIDE_OF_GATE)
    game = make_game(world, state)
    assert game.act({"action": "interact", "argument": {"target": "gate"}}).player.result.ok
    assert game.state.entities["gate"].open is True
    assert game.act({"action": "move", "argument": {"to": "cave"}}).player.result.ok


def test_talking_to_merchant_returns_briefing_and_changes_only_memory(world, state):
    move_to(state, "player", NEXT_TO_MERCHANT)
    step = make_game(world, state).act({"action": "interact", "argument": {"target": "merchant", "say": "hello"}})
    data = step.player.result.data
    assert data["player_said"] == "hello"
    assert data["briefing"]["offers"] == {"sword": "gold"}
    assert data["briefing"]["first_meeting"] is True
    after = step.state_after.model_copy(deep=True)
    after.turn, after.journal, after.talking_to = step.state_before.turn, [], None
    after.entities["merchant"].memory = []
    assert after == step.state_before, "talking only adds to memories, the journal and the conversation focus"


def test_attack_hit_uses_derived_attack(world, state):
    state.player.inventory, state.player.equipped = ["sword"], "sword"
    move_to(state, "player", NEXT_TO_GOBLIN)
    # 20: player hits. 1: goblin's counterattack misses.
    step = make_game(world, state, rolls=[20, 1]).act({"action": "attack", "argument": {"target": "goblin"}})
    assert step.player.result.data["hit"] is True
    assert step.player.result.data["damage"] == 3
    assert step.state_after.entities["goblin"].hp == 2


def test_attack_miss_deals_no_damage(world, state):
    move_to(state, "player", NEXT_TO_GOBLIN)
    step = make_game(world, state, rolls=[1, 1]).act({"action": "attack", "argument": {"target": "goblin"}})
    assert step.player.result.data["hit"] is False
    assert step.state_after.entities["goblin"].hp == 5


def test_hp_never_goes_below_zero(world, state):
    state.player.equipped, state.player.inventory = "sword", ["sword"]
    state.entities["goblin"].hp = 1
    move_to(state, "player", NEXT_TO_GOBLIN)
    step = make_game(world, state, rolls=[20]).act({"action": "attack", "argument": {"target": "goblin"}})
    assert step.state_after.entities["goblin"].hp == 0
    assert step.player.result.data["defeated"] is True


def test_turn_counts_only_legal_actions(world, state):
    game = make_game(world, state)
    game.act({"action": "move", "argument": {"direction": "west"}})   # illegal
    game.act({"action": "move", "argument": {"to": "merchant"}})      # legal
    assert game.state.turn == 1


def test_start_position_constant_matches_world(world):
    assert tuple(world.player_start.pos) == START
    assert world.entities["gate"].pos == (5, 2)
    assert CAVE_SIDE_OF_GATE == (6, 2)
