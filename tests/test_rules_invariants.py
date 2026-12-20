"""Invariants on the small world built in code: what must always hold, and the checks that catch a state
changed outside the log.
"""

from gm.engine.models.world import Belief, Status
from gm.engine.rules.steps import (
    invariants,
)
from tests.rules_world import (
    fresh_rules,
)
from tests.social_support import make_round

# ====================================================================== invariants


def test_invariants_hold_at_start():
    world, state = fresh_rules()
    assert invariants(world, state) == []


def test_invariant_catches_a_score_set_outside_the_log():
    world, state = fresh_rules()
    state.characters["guard"].scores["player"] = 0
    assert any("outside the score log" in p for p in invariants(world, state))


def test_invariant_catches_a_belief_without_a_claim():
    world, state = fresh_rules()
    state.characters["guard"].beliefs["f_quiet"] = Belief(stance="believed", source="cook", strong=False)
    assert any("no claim behind it" in p for p in invariants(world, state))


def test_invariant_catches_two_shots_and_double_turns():
    world, state = fresh_rules()
    state.shots = 2
    problems = invariants(world, state, acted=["cook", "cook"])
    assert any("silver bullets" in p for p in problems) and any("more than once" in p for p in problems)


def test_status_view_tells_detained_from_held_still():
    from gm.engine.prompts.views import people

    world, state = fresh_rules()
    state.characters["wolf"].statuses.append(Status(name="detained", since=1, until=2))
    row = next(r for r in people(make_round(world, state), "guard") if r["id"] == "wolf")
    assert "dodge" in row["status"][0] and "cannot dodge" not in row["status"][0]
    state.characters["wolf"].statuses.append(Status(name="held_still", since=1, until=2))
    row = next(r for r in people(make_round(world, state), "guard") if r["id"] == "wolf")
    assert row["status"] == ["tied down"]  # the world's words for it (D42)
