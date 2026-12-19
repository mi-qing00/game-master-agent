"""The standoff and the shot, on the small world built in code: holding at gunpoint, detaining with a
helper, the silver test, each shoot case's ending (D42), and world rules that fire at round end.
"""

import pytest

from gm.engine.rules import commands
from gm.engine.rules.primitives import Ctx, first_failure, run_effects
from gm.engine.rules.round import (
    change_score,
    label,
)
from gm.engine.rules.steps import (
    end_round,
)
from tests.rules_world import (
    BY_KEEPER,
    BY_WOLF,
    fresh_rules,
    hostile_guard,
    rules_round,
)
from tests.social_support import make_round, place, seen


def test_shoot_waits_one_round_after_the_rifle_is_raised():
    world, state = fresh_rules()
    change_score(make_round(world, state, number=2), "guard", "wolf", "test", "test", 0, set_at_least=100)
    assert commands.check(make_round(world, state, number=2), "guard", "shoot", {"target": "wolf"}).reason == (
        "no_standoff")  # hostile is not enough: he has to hold him first
    commands.run(make_round(world, state, number=2), "guard", "detain", {"target": "wolf"})
    assert commands.check(make_round(world, state, number=2), "guard", "shoot", {"target": "wolf"}).reason == (
        "no_standoff")
    assert commands.check(make_round(world, state, number=3), "guard", "shoot", {"target": "wolf"}).ok


def test_the_hold_lapses_unless_he_renews_it_and_a_renewal_keeps_its_start():
    world, state = fresh_rules()
    change_score(make_round(world, state, number=1), "guard", "wolf", "test", "test", 0, set_at_least=100)
    commands.run(make_round(world, state, number=1), "guard", "detain", {"target": "wolf"})
    assert not commands.check(make_round(world, state, number=3), "guard", "shoot", {"target": "wolf"}).ok
    commands.run(make_round(world, state, number=2), "guard", "detain", {"target": "wolf"})
    standoff = next(s for s in state.characters["guard"].statuses if s.name == "standoff")
    assert standoff.since == 1 and standoff.until == 3
    assert commands.check(make_round(world, state, number=3), "guard", "shoot", {"target": "wolf"}).ok


def test_attitude_toward_anyone_here():
    world, state = fresh_rules()
    rnd = make_round(world, state)
    node = {"op": "attitude", "toward": "anyone_here", "is": ["hostile"]}
    assert first_failure(Ctx(rnd=rnd, actor="guard"), [node]) is not None
    change_score(rnd, "guard", "cook", "test", "test", 0, set_at_least=100)  # the cook is in the back room
    assert first_failure(Ctx(rnd=rnd, actor="guard"), [node]) is not None
    change_score(rnd, "guard", "wolf", "test", "test", 0, set_at_least=100)
    assert first_failure(Ctx(rnd=rnd, actor="guard"), [node]) is None


# The ladder (D42): exposed and held -> good; exposed and free -> he dodges; not exposed -> he dies a man,
# held or not, because a beast still passing as a man cannot move faster than one.


@pytest.mark.parametrize("target,exposed,held,ending", [
    ("wolf", True, True, "good"), ("wolf", True, False, "dodged"),
    ("wolf", False, True, "man"), ("wolf", False, False, "man"),
    ("player", False, False, "ghost"), ("keeper", False, False, "wrong")])
def test_each_shoot_case_ends_the_night_its_way(target, exposed, held, ending):
    world, state = fresh_rules()
    hostile_guard(world, state, target)
    rnd = make_round(world, state, number=2)
    for status, on in (("exposed", exposed), ("held_still", held)):
        if on:
            run_effects(Ctx(rnd=rnd, actor="player"), [{"op": "set_status", "who": target, "name": status}])
    commands.run(rnd, "guard", "shoot", {"target": target})
    assert state.ending == ending and state.shots == 1
    assert state.characters[target].alive is (ending == "dodged")


def test_the_silver_test_exposes_the_wolf_without_showing_it():
    from gm.engine.prompts.views import people

    world, state = fresh_rules()
    state.holders["silver"] = "player"
    place(state, "player", BY_WOLF)
    rnd = make_round(world, state, number=2)
    commands.run(rnd, "player", "use", {"item": "silver", "target": "wolf"})
    assert any(s.name == "exposed" and s.until is None for s in state.characters["wolf"].statuses)
    row = next(r for r in people(rnd, "guard") if r["id"] == "wolf")
    assert "status" not in row  # witnesses learn the flinch as a fact; the status is the engine's own


def test_detain_needs_a_cooperative_helper():
    _, state, rnd = rules_round()
    state.holders["rope"] = "player"
    place(state, "player", BY_WOLF)
    assert commands.check(rnd, "player", "detain", {"target": "wolf"}).reason == "no_helper"
    state.characters["keeper"].scores["player"] = 5
    assert commands.run(rnd, "player", "detain", {"target": "wolf"}).ok
    assert {s.name for s in state.characters["wolf"].statuses} == {"detained", "held_still"}


def test_gunpoint_detain_refused_toward_someone_trusted():
    _, state, rnd = rules_round()
    state.characters["guard"].scores["cook"] = 10
    place(state, "cook", (8, 2))
    assert commands.check(rnd, "guard", "detain", {"target": "cook"}).reason == "attitude"
    assert commands.check(rnd, "guard", "detain", {"target": "wolf"}).ok


# ====================================================================== world rules


def test_silver_test_reveals_the_flinch_and_the_silver_comes_back():
    world, state, rnd = rules_round()
    state.holders["silver"] = "player"
    place(state, "player", BY_WOLF)
    commands.run(rnd, "player", "give", {"item": "silver", "target": "wolf"})
    assert state.characters["guard"].beliefs["f_flinch"].strong
    assert state.holders["silver"] == "player"
    assert label(world, state, "guard", "wolf") == "hostile"  # first-hand support


def test_silver_proof_clears_an_innocent_and_pleases_the_guard():
    _, state, rnd = rules_round()
    state.holders["silver"] = "player"
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "use", {"item": "silver", "target": "keeper"})
    assert any("without flinching" in t for t in seen(rnd, "player"))
    assert state.characters["guard"].scores["player"] == 15  # public_silver_test -25


def test_round_end_rule_fires_at_its_turn():
    world, state = fresh_rules()
    end_round(make_round(world, state, number=4))
    assert state.ending is None
    end_round(make_round(world, state, number=5))
    assert state.ending == "peak"


def test_someone_who_wants_the_target_held_helps_hold_him():
    world, state = fresh_rules()
    rnd = make_round(world, state)
    ctx = Ctx(rnd=rnd, actor="player", params={"target": "wolf"})
    helper = [{"op": "helper", "attitude": ["cooperative"], "against_target": ["hostile"]}]
    state.characters["keeper"].scores["player"] = 60  # wary of her
    state.characters["guard"].scores["player"] = 60
    assert first_failure(ctx, helper) is not None
    state.characters["guard"].scores["wolf"] = 100  # hostile to the one she would tie down
    assert first_failure(ctx, helper) is None and ctx.out["helper"] == "guard"
    assert first_failure(ctx, [{"op": "helper", "attitude": ["cooperative"]}]) is not None  # not without the key
