"""World data on the small world built in code (tests/rules_world.py): loading and the loader's refusals,
handles and reason codes, memory seeds, aims, and every requirement and effect primitive.
"""

import pytest

from gm.engine.models.world import SocialWorld
from gm.engine.rules import commands
from gm.engine.rules.grid import people_in
from gm.engine.rules.primitives import EFFECTS, REQUIREMENTS, Ctx, first_failure, run_effects
from gm.engine.rules.round import (
    believe,
    believes,
)
from gm.engine.rules.steps import (
    new_social_state,
)
from tests.rules_world import (
    BY_WOLF,
    fresh_rules,
    rule_named,
    rules_round,
    rules_world_data,
)
from tests.social_support import make_round, place, seen

# ====================================================================== world file and handles


def test_world_loads_with_every_handle_type():
    world, _ = fresh_rules()
    assert world.handle_type("guard").value == "character"
    assert world.handle_type("gift").value == "item"
    assert world.handle_type("cellar").value == "fixture"
    assert world.handle_type("f_shot_arm").value == "fact"
    assert world.handle_type("back").value == "area"
    assert world.area_of((4, 2)) == "front"  # the doorway belongs to the front room


def test_hidden_changes_and_self_describing_effects_need_no_look():
    data = rules_world_data()
    data["rules"]["statuses"]["rattled"] = {"hidden": True}
    rule_named(data, "wolf_scares_the_fearful").pop("look")
    SocialWorld.model_validate(data)  # a hidden status is engine bookkeeping
    data = rules_world_data()
    rule = rule_named(data, "wolf_scares_the_fearful")
    rule.pop("look")
    rule["then"] = [{"op": "notice", "text": "{actor} goes pale."},
                    {"op": "cases", "cases": [{"when": [], "then": rule["then"]}]}]
    SocialWorld.model_validate(data)  # the notice tells it, for every branch beside it


def test_every_effect_declares_whether_it_can_be_seen():
    from gm.engine.rules.primitives import EFFECT_SIGHT

    assert set(EFFECT_SIGHT) == set(EFFECTS)


def test_a_belief_rule_shows_its_look_to_the_room():

    world, state = fresh_rules()
    world.characters["keeper"].tags.append("fearful")
    rnd = make_round(world, state)
    believe(rnd, "keeper", "a_wolf", "test")
    assert "The keeper goes pale." in seen(rnd, "player")
    assert any(s.name == "rattled" for s in state.characters["keeper"].statuses)


# ====================================================================== memory, wants, reach (D47)


def test_a_seed_is_remembered_only_by_those_who_were_there():
    from gm.engine.rules.chronicle import perceived
    from gm.engine.rules.steps import new_social_state

    data = rules_world_data()
    data["seed"] = [{"kind": "said", "actor": "guard", "to": ["player"], "witnesses": ["guard", "player"],
                     "words": "You came in after me."}]
    world = SocialWorld.model_validate(data)
    state = new_social_state(world, "t")
    assert perceived(state.chronicle, "guard") == ['The guard said to the hero: "You came in after me."']
    assert perceived(state.chronicle, "player") == perceived(state.chronicle, "guard")
    assert perceived(state.chronicle, "keeper") == []
    assert state.chronicle[0].round == 0


@pytest.mark.parametrize("seed,message", [
    ({"kind": "said", "actor": "ghost", "words": "Boo.", "witnesses": []}, "ghost"),
    ({"kind": "said", "actor": "guard", "to": ["player"], "witnesses": ["guard"]}, "words"),
    ({"kind": "notice", "text": "Snow.", "witnesses": ["nobody"]}, "nobody"),
])
def test_a_bad_seed_is_refused(seed, message):
    data = rules_world_data()
    data["seed"] = [seed]
    with pytest.raises(ValueError, match=message):
        SocialWorld.model_validate(data)


def test_an_aim_is_let_go_after_its_times_and_waits_its_every():
    from gm.engine.rules.steps import aims_due, took_turn

    data = rules_world_data()
    data["characters"]["keeper"]["aims"] = [{"from_turn": 1, "to_turn": 10, "goal": "Ask for supper money.",
                                            "times": 2, "every": 3}]
    world = SocialWorld.model_validate(data)
    state = fresh_rules()[1]
    asked = []
    for number in range(1, 11):
        rnd = make_round(world, state, number=number)
        for turn in aims_due(rnd):
            if turn.npc == "keeper":
                took_turn(rnd, turn)
                asked.append(number)
    assert asked == [1, 4]
    assert state.characters["keeper"].aim_turns == {"0": [1, 4]}


def test_none_holds_only_when_no_child_holds():
    world, state = fresh_rules()
    ctx = Ctx(rnd=make_round(world, state), actor="player")
    assert first_failure(ctx, [{"op": "none", "none": [{"op": "holds", "item": "rope", "who": "player"}]}]) is None
    failure = first_failure(ctx, [{"op": "none", "none": [{"op": "holds", "item": "gift", "who": "player"}]}])
    assert failure is not None and failure[0] == "requirement_failed"


@pytest.mark.parametrize("change,message", [
    (lambda d: d["commands"]["move"].update(effects=[{"op": "teleport"}]), "unknown primitive 'teleport'"),
    (lambda d: d["characters"]["guard"]["commands"].append("detain_rope"), "share a name"),
    (lambda d: d["items"]["gift"].update(holder="ghost"), "holder"),
    # D46 (D43.5): nothing may happen unseen or not at all.
    (lambda d: d["commands"].update(wave={"name": "wave", "description": "Wave."}),
     "wave has no effects and no event rule reacts to it"),
    (lambda d: rule_named(d, "wolf_scares_the_fearful").pop("look"), "rattled can be seen, so the rule needs a look"),
    (lambda d: d["commands"]["move"].update(broadcast=False), "move can be seen but the command neither broadcasts"),
    (lambda d: d["commands"]["talk"].update(optional=["shout"]), "optional"),
])
def test_world_rejects_bad_data(change, message):
    data = rules_world_data()
    change(data)
    with pytest.raises(ValueError, match=message):
        SocialWorld.model_validate(data)


@pytest.mark.parametrize("verb,params,reason", [
    ("give", {"item": "cellar", "target": "keeper"}, "wrong_target_type"),
    ("give", {"item": "gift", "target": "hearth"}, "wrong_target_type"),
    ("give", {"item": "dragon", "target": "keeper"}, "unknown_target"),
    ("fly", {}, "unknown_action"),
    ("give", {"item": "gift"}, "malformed_proposal"),
    ("give", {"item": "silver", "target": "keeper"}, "item_not_in_inventory"),
    ("give", {"item": "gift", "target": "guard"}, "target_not_adjacent"),
    ("talk", {"to": ["cook"], "words": "hi"}, "not_same_area"),
    ("inspect", {"target": "stove"}, "not_same_area"),
    ("inspect", {"target": "rope"}, "not_visible"),
    ("detain", {"target": "keeper"}, "item_not_in_inventory"),
])
def test_refusals_carry_reason_codes(verb, params, reason):
    _, state, rnd = rules_round()
    before = state.model_dump()
    outcome = commands.check(rnd, "player", verb, params)
    assert not outcome.ok and outcome.reason == reason
    assert state.model_dump() == before


def test_refused_run_changes_nothing_and_notifies_player():
    _, state, rnd = rules_round()
    before = state.model_dump()
    commands.run(rnd, "player", "give", {"item": "gift", "target": "guard"})
    assert state.model_dump() == before
    assert rnd.notices[0]["kind"] == "refusal"


def test_new_state_is_built_from_data_only():
    world, _ = fresh_rules()
    state = new_social_state(world, "x")
    assert state.holders["bullet"] == "guard" and state.fixtures["cellar"] == "locked"
    assert believes(state, "cook", "f_quiet")
    assert state.characters["keeper"].scores == {"player": 40, "wolf": 30, "guard": 45, "cook": 15}
    assert state.characters["guard"].scores["cook"] == 40  # the "*" wildcard
    assert state.characters["player"].scores == {}


def test_people_in_lists_the_living_in_an_area():
    world, state = fresh_rules()
    everyone = people_in(world, state, "front")
    assert "player" in everyone and "cook" not in everyone
    assert "player" not in people_in(world, state, "front", exclude="player")
    state.characters["guard"].alive = False
    assert "guard" not in people_in(world, state, "front")
    assert people_in(world, state, None) == []


# ====================================================================== requirements and effects


def test_every_primitive_is_registered_once():
    assert set(REQUIREMENTS).isdisjoint(set(EFFECTS) - {"any"})
    for name in ("holds", "target_holds", "same_area", "adjacent", "at_fixture", "target_tag", "target_not_tag",
                 "knows", "fixture_state", "status", "not_status"):
        assert name in REQUIREMENTS
    for name in ("move", "transfer_item", "consume", "speak", "reveal", "set_fixture_state", "set_status", "kill",
                 "wound", "end_game"):
        assert name in EFFECTS


def test_requirement_primitives():
    _, _, rnd = rules_round()
    ctx = Ctx(rnd=rnd, actor="keeper", params={"target": "player"})
    assert first_failure(ctx, [{"op": "holds", "item": "rope"}]) is None
    assert first_failure(ctx, [{"op": "target_holds", "item": "gift"}]) is None
    assert first_failure(ctx, [{"op": "at_fixture", "fixture": "cellar"}]) is None
    assert first_failure(ctx, [{"op": "fixture_state", "fixture": "cellar", "state": "locked"}]) is None
    assert first_failure(ctx, [{"op": "knows", "fact": "f_bloody_hand"}]) is None
    assert first_failure(ctx, [{"op": "knows", "fact": "f_shot_arm"}])[0] == "not_known"
    assert first_failure(ctx, [{"op": "target_not_tag", "tag": "werewolf"}]) is None
    assert first_failure(ctx, [{"op": "target_tag", "tag": "werewolf", "who": "wolf"}]) is None
    assert first_failure(ctx, [{"op": "attitude", "toward": "player", "is": ["suspicious"]}]) is None
    assert first_failure(ctx, [{"op": "status", "who": "player", "name": "detained"}])[0] == "status"
    assert first_failure(ctx, [{"op": "not_status", "who": "player", "name": "detained"}]) is None


def test_effect_primitives():
    _, state, rnd = rules_round(number=3)
    ctx = Ctx(rnd=rnd, actor="guard", params={"target": "cook"})
    run_effects(ctx, [
        {"op": "transfer_item", "item": "rifle", "to": "cook"},
        {"op": "consume", "item": "bullet"},
        {"op": "set_fixture_state", "fixture": "cellar", "state": "unlocked"},
        {"op": "set_status", "who": "target", "name": "detained", "rounds": 2},
        {"op": "wound", "who": "target"},
    ])
    assert state.holders["rifle"] == "cook" and "bullet" not in state.holders
    assert state.fixtures["cellar"] == "unlocked"
    assert state.characters["cook"].statuses[0].until == 4
    assert state.characters["cook"].wounded
    run_effects(ctx, [{"op": "kill", "who": "target"}, {"op": "end_game", "ending": "dodged"},
                      {"op": "end_game", "ending": "peak"}])
    assert not state.characters["cook"].alive and state.ending == "dodged"  # the first ending stands


def test_inspect_reveals_authored_fact_first_hand():
    _, state, rnd = rules_round()
    place(state, "player", BY_WOLF)
    outcome = commands.run(rnd, "player", "inspect", {"target": "wolf"})
    assert outcome.ok and "without a limp" in outcome.out["inspect"]
    belief = state.characters["player"].beliefs["f_no_limp"]
    assert belief.strong and belief.source == "inspect"


def test_inspect_item_shows_use_hint():
    _, _, rnd = rules_round()
    outcome = commands.run(rnd, "player", "inspect", {"target": "medicine"})
    assert "heal anyone who drinks it" in outcome.out["inspect"]


def test_unlock_changes_the_fixture_state_once():
    _, state, rnd = rules_round()
    assert commands.run(rnd, "keeper", "unlock", {"fixture": "cellar"}).ok
    assert state.fixtures["cellar"] == "unlocked"
    assert commands.check(rnd, "keeper", "unlock", {"fixture": "cellar"}).reason == "fixture_state"


@pytest.mark.parametrize("appearance,refused", [
    ("A broad man leaning on the hearth.", True),        # a fixture's name
    ("A broad man warming his hands at the cellar.", True),
    ("A broad man in from the back.", True),             # a room, in a placing phrase
    ("A broad man with a scar across his back.", False),  # a body part, not a place
    ("A broad man with a scar and a patch over one eye.", False),
])
def test_an_appearance_may_not_place_its_character(appearance, refused):
    data = rules_world_data()
    data["characters"]["guard"]["card"]["appearance"] = appearance
    if refused:
        with pytest.raises(ValueError, match="places them"):
            SocialWorld.model_validate(data)
    else:
        SocialWorld.model_validate(data)
