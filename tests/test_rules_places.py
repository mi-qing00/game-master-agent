"""Places on the small world built in code: walking and its refusals, next to (diagonals, not round a wall
corner), reach, items lying at fixtures, rooms, and the layout told from where she stands.
"""

import pytest

from gm.engine.models.world import SocialWorld
from gm.engine.prompts.views import layout
from gm.engine.rules import commands
from gm.engine.rules.grid import area_of, next_to
from gm.engine.rules.primitives import Ctx, run_effects
from gm.frontends.cli.screens import scene_text
from tests.rules_world import (
    BY_COOK,
    BY_GUARD,
    fresh_rules,
    rules_round,
    rules_world_data,
)
from tests.social_support import make_round, place, seen


def _take_world():
    data = rules_world_data()
    data["commands"]["take"] = {"name": "take", "description": "Take an item lying at a fixture.",
                                "params": {"item": "item"}, "requires": [{"op": "within_reach", "item": "$item"}],
                                "effects": [{"op": "transfer_item", "item": "$item", "to": "actor"}],
                                "describe": "{actor} takes the {item}"}
    data["characters"]["player"]["commands"].append("take")
    data["fixtures"]["stove"].pop("on_arrive")
    return SocialWorld.model_validate(data)


def test_an_item_lying_at_a_fixture_is_taken_only_within_reach():
    world = _take_world()
    state = fresh_rules()[1]
    rnd = make_round(world, state)
    refused = commands.run(rnd, "player", "take", {"item": "lantern"})  # at (5, 3); the stove is at (1, 3)
    assert not refused.ok and refused.reason == "not_within_reach"
    place(state, "player", (2, 3))
    assert commands.run(rnd, "player", "take", {"item": "lantern"}).ok
    assert state.holders["lantern"] == "player"
    held = commands.run(rnd, "player", "take", {"item": "rope"})  # in the keeper's hands, not lying anywhere
    assert not held.ok and held.reason == "not_within_reach"


def test_move_walks_to_a_place_and_stops_next_to_people():
    _, state, rnd = rules_round()
    assert commands.run(rnd, "player", "move", {"to": "cook"}).ok
    pos, cook = state.characters["player"].pos, state.characters["cook"].pos
    assert abs(pos[0] - cook[0]) + abs(pos[1] - cook[1]) == 1


def test_detained_characters_cannot_move():
    _, _, rnd = rules_round()
    run_effects(Ctx(rnd=rnd, actor="guard"), [{"op": "set_status", "who": "cook", "name": "detained", "rounds": 2}])
    assert commands.check(rnd, "cook", "move", {"to": "front"}).reason == "status"


# ====================================================================== failures are reported, never silent (D37)


def test_a_walk_with_no_free_place_to_stop_is_refused_not_logged_as_done():
    _, state, rnd = rules_round()
    place(state, "guard", (9, 3))  # the cellar door in the corner at (9, 4): the keeper west of it, these two
    place(state, "cook", (8, 3))   # on its other free sides, the diagonal included
    before = state.model_dump()
    outcome = commands.run(rnd, "player", "move", {"to": "cellar"})
    assert not outcome.ok and outcome.reason == "no_path"
    assert state.model_dump() == before and rnd.notices[0]["kind"] == "refusal"


def test_a_walk_squeezes_past_people_but_not_furniture():
    _, state, rnd = rules_round()
    place(state, "player", (5, 1))  # wall to the west, the wolf to the east, the cook below
    place(state, "cook", (5, 2))
    assert commands.run(rnd, "player", "move", {"to": "keeper"}).ok
    x, y = state.characters["player"].pos
    assert max(abs(x - 8), abs(y - 4)) == 1 and (x, y) not in {(6, 1), (5, 2)}


def test_a_walk_to_where_one_already_is_moves_nothing_and_is_fine():
    _, state, rnd = rules_round()
    place(state, "player", BY_GUARD)
    outcome = commands.run(rnd, "player", "move", {"to": "guard"})
    assert outcome.ok and outcome.out["moved"] == 0 and state.characters["player"].pos == BY_GUARD


def test_a_walk_goes_only_to_a_place_on_the_map():
    world, _, rnd = rules_round()
    assert world.handle_type("home") is None
    assert not commands.run(rnd, "player", "move", {"to": "home"}).ok


# ====================================================================== places, moods, layout (D40)


def test_an_item_lies_at_a_fixture_until_someone_walks_there():
    _, state, rnd = rules_round()
    assert commands.run(rnd, "player", "move", {"to": "stove"}).ok
    assert state.holders["lantern"] == "player"
    assert any(t == "The hero takes the lantern." for t in seen(rnd, "player"))
    assert any(r["kind"] == "arrived" and r["fixture"] == "stove" for r in rnd.records)


def test_the_layout_is_told_from_where_she_stands():
    world, state = fresh_rules()
    around = layout(world, state, "player")  # at (5, 3), facing north
    assert any(e.startswith("ahead and to your right, the hearth") for e in around)
    assert "to your left, through a doorway, the back" in around
    assert "- To your left, through a doorway, the back." in scene_text(world, state, "player").splitlines()
    place(state, "player", (8, 1))
    assert "to your left, the hearth, right beside you" in layout(world, state, "player")


def test_next_to_counts_diagonals_but_not_across_a_wall_corner():
    world, _, _ = rules_round()
    assert next_to(world, (5, 3), (6, 4)) and next_to(world, (5, 3), (5, 4))
    assert not next_to(world, (5, 3), (7, 3))
    assert not next_to(world, (3, 1), (5, 2))  # two apart
    assert not next_to(world, (3, 4), (4, 5))  # (3, 5) and (4, 4) are both wall: no reaching round the corner


def test_a_diagonal_neighbour_can_be_handed_things_and_reached():
    _, state, rnd = rules_round()
    place(state, "player", (7, 3))
    place(state, "keeper", (8, 4))
    assert commands.run(rnd, "player", "move", {"to": "keeper"}).out["moved"] == 0  # already beside him


def test_a_fixture_set_in_a_wall_belongs_to_the_room_it_opens_onto():
    world, state = fresh_rules()
    data = world.model_dump(mode="json")
    data["fixtures"]["hatch"] = {"pos": [7, 5], "description": "A trapdoor in the floor's edge.", "name": "the hatch"}
    walled = SocialWorld.model_validate(data)
    assert not walled.is_floor((7, 5)) and walled.room_of_fixture("hatch") == walled.area_of((7, 4))
    data["fixtures"]["hatch"]["pos"] = [0, 0]  # a corner touches no floor
    with pytest.raises(ValueError, match="neither floor nor a wall beside a room"):
        SocialWorld.model_validate(data)


def test_walking_up_to_someone_ends_in_their_room():
    """D49: the doorway (4, 2) belongs to the front room; a walk to the hero in the back room ends beside her
    inside it, not in the doorway where neither could talk to the other."""
    world, state, rnd = rules_round()
    place(state, "player", BY_COOK)
    assert commands.run(rnd, "guard", "move", {"to": "player"}).ok
    assert area_of(world, state, "guard") == "back"
    assert next_to(world, state.characters["guard"].pos, BY_COOK)
