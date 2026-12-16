"""Unit tests for the social engine: handles, primitives, scores, beliefs, detectors (no model)."""

import pytest

from gm.models.social import Manner, SocialWorld
from gm.social import commands
from gm.social.engine import end_round, invariants, new_social_state
from gm.social.primitives import EFFECTS, REQUIREMENTS, Ctx, first_failure, run_effects
from gm.social.round import (
    add_claim,
    believe,
    believes,
    change_score,
    doubt,
    judge_claim,
    label,
    persuasion_roll,
    resolve_choice,
)
from tests.social_support import fresh, inn_data, make_round, place

# ====================================================================== world file and handles


def test_inn_world_loads_with_every_handle_type():
    world, _ = fresh()
    assert world.handle_type("hunter").value == "character"
    assert world.handle_type("cake").value == "item"
    assert world.handle_type("stairs").value == "fixture"
    assert world.handle_type("f_shot_left_arm").value == "fact"
    assert world.handle_type("kitchen").value == "area"
    assert world.area_of((6, 3)) == "hall"  # the doorway belongs to the hall


def test_world_rejects_unknown_primitive():
    data = inn_data()
    data["commands"]["move"]["effects"] = [{"op": "teleport"}]
    with pytest.raises(ValueError, match="unknown primitive 'teleport'"):
        SocialWorld.model_validate(data)


def test_world_rejects_two_menu_commands_with_one_name():
    data = inn_data()
    data["characters"]["hunter"]["commands"].append("detain_rope")
    with pytest.raises(ValueError, match="share a name"):
        SocialWorld.model_validate(data)


def test_world_rejects_item_held_by_nobody():
    data = inn_data()
    data["items"]["cake"]["holder"] = "ghost"
    with pytest.raises(ValueError, match="holder"):
        SocialWorld.model_validate(data)


@pytest.mark.parametrize("verb,params,reason", [
    ("give", {"item": "stairs", "target": "innkeeper"}, "wrong_target_type"),
    ("give", {"item": "cake", "target": "fireplace"}, "wrong_target_type"),
    ("give", {"item": "dragon", "target": "innkeeper"}, "unknown_target"),
    ("fly", {}, "unknown_action"),
    ("give", {"item": "cake"}, "malformed_proposal"),
    ("give", {"item": "silver_cutlery", "target": "innkeeper"}, "item_not_in_inventory"),
    ("give", {"item": "cake", "target": "hunter"}, "target_not_adjacent"),
    ("talk", {"to": ["chef"], "words": "hi"}, "not_same_area"),
    ("inspect", {"target": "stove"}, "not_same_area"),
    ("inspect", {"target": "rope"}, "not_visible"),
    ("detain", {"target": "innkeeper"}, "item_not_in_inventory"),
])
def test_refusals_carry_reason_codes(verb, params, reason):
    world, state = fresh()
    rnd = make_round(world, state)
    before = state.model_dump()
    outcome = commands.check(rnd, "player", verb, params)
    assert not outcome.ok and outcome.reason == reason
    assert state.model_dump() == before


def test_refused_run_changes_nothing_and_notifies_player():
    world, state = fresh()
    rnd = make_round(world, state)
    before = state.model_dump()
    commands.run(rnd, "player", "give", {"item": "cake", "target": "hunter"})
    assert state.model_dump() == before
    assert rnd.notices[0]["kind"] == "refusal"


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
    world, state = fresh()
    rnd = make_round(world, state)
    ctx = Ctx(rnd=rnd, actor="innkeeper", params={"target": "player"})
    assert first_failure(ctx, [{"op": "holds", "item": "rope"}]) is None
    assert first_failure(ctx, [{"op": "target_holds", "item": "cake"}]) is None
    assert first_failure(ctx, [{"op": "at_fixture", "fixture": "stairs"}]) is None
    assert first_failure(ctx, [{"op": "fixture_state", "fixture": "stairs", "state": "locked"}]) is None
    assert first_failure(ctx, [{"op": "knows", "fact": "f_left_hand_bleeds"}]) is None
    assert first_failure(ctx, [{"op": "knows", "fact": "f_shot_left_arm"}])[0] == "not_known"
    assert first_failure(ctx, [{"op": "target_not_tag", "tag": "werewolf"}]) is None
    assert first_failure(ctx, [{"op": "target_tag", "tag": "werewolf", "who": "woodcutter"}]) is None
    assert first_failure(ctx, [{"op": "attitude", "toward": "player", "is": ["suspicious"]}]) is None
    assert first_failure(ctx, [{"op": "status", "who": "player", "name": "detained"}])[0] == "status"
    assert first_failure(ctx, [{"op": "not_status", "who": "player", "name": "detained"}]) is None


def test_effect_primitives():
    world, state = fresh()
    rnd = make_round(world, state, number=3)
    ctx = Ctx(rnd=rnd, actor="hunter", params={"target": "chef"})
    run_effects(ctx, [
        {"op": "transfer_item", "item": "rifle", "to": "chef"},
        {"op": "consume", "item": "silver_bullet"},
        {"op": "set_fixture_state", "fixture": "stairs", "state": "unlocked"},
        {"op": "set_status", "who": "target", "name": "detained", "rounds": 2},
        {"op": "wound", "who": "target"},
    ])
    assert state.holders["rifle"] == "chef" and "silver_bullet" not in state.holders
    assert state.fixtures["stairs"] == "unlocked"
    assert state.characters["chef"].statuses[0].until == 4
    assert state.characters["chef"].wounded
    run_effects(ctx, [{"op": "kill", "who": "target"}, {"op": "end_game", "ending": "wasted_bullet"},
                      {"op": "end_game", "ending": "frenzy"}])
    assert not state.characters["chef"].alive and state.ending == "wasted_bullet"


def test_move_walks_to_a_place_and_stops_next_to_people():
    world, state = fresh()
    rnd = make_round(world, state)
    assert commands.run(rnd, "player", "move", {"to": "chef"}).ok
    pos, chef = state.characters["player"].pos, state.characters["chef"].pos
    assert abs(pos[0] - chef[0]) + abs(pos[1] - chef[1]) == 1
    assert commands.run(rnd, "player", "move", {"to": "home"}).ok
    assert state.characters["player"].pos == (10, 5)


def test_detained_characters_cannot_move():
    world, state = fresh()
    rnd = make_round(world, state)
    run_effects(Ctx(rnd=rnd, actor="hunter"), [{"op": "set_status", "who": "chef", "name": "detained", "rounds": 2}])
    assert commands.check(rnd, "chef", "move", {"to": "hall"}).reason == "status"


def test_inspect_reveals_authored_fact_first_hand():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (9, 3))
    outcome = commands.run(rnd, "player", "inspect", {"target": "woodcutter"})
    assert outcome.ok and "without a limp" in outcome.out["inspect"]
    belief = state.characters["player"].beliefs["f_walks_without_limp"]
    assert belief.strong and belief.source == "inspect"


def test_inspect_item_shows_use_hint():
    world, state = fresh()
    rnd = make_round(world, state)
    outcome = commands.run(rnd, "player", "inspect", {"target": "blackberry_wine"})
    assert "heal anyone who drinks it" in outcome.out["inspect"]


# ====================================================================== scores and labels


@pytest.mark.parametrize("value,expected", [(0, "cooperative"), (19, "cooperative"), (20, "trustful"),
                                            (39, "trustful"), (40, "suspicious"), (99, "suspicious"),
                                            (100, "hostile"), (150, "hostile")])
def test_score_labels(value, expected):
    world, _ = fresh()
    assert world.label(value) == expected


def test_start_scores_from_data():
    world, state = fresh()
    assert state.characters["innkeeper"].scores == {"player": 40, "woodcutter": 30, "hunter": 45, "chef": 15}
    assert state.characters["hunter"].scores["chef"] == 40
    assert state.characters["player"].scores == {}


def test_event_detector_gift_softens_the_chef():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (4, 3))
    commands.run(rnd, "player", "give", {"item": "cake", "target": "chef"})
    assert label(world, state, "chef", "player") == "cooperative"
    assert any(r["kind"] == "appraisal" and r["category"] == "gives_gift" for r in rnd.records)


def test_manner_detector_only_for_perceivers():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (11, 5))
    commands.run(rnd, "player", "talk", {"to": ["innkeeper"], "words": "Pay up or else"}, manner=Manner.THREATENING)
    assert state.characters["innkeeper"].scores["player"] == 70  # threatens_inn
    assert state.characters["chef"].scores["player"] == 25       # in the kitchen, perceived nothing


# ====================================================================== perception and conversations


def test_watchful_see_everything_others_only_what_is_aimed_at_them():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (11, 5))
    commands.run(rnd, "player", "give", {"item": "coin_purse", "target": "innkeeper"})
    assert any("gives the coin purse" in t for t in rnd.perceived["hunter"])  # watchful
    assert "woodcutter" not in rnd.perceived                                # not watchful, not aimed at


def test_conversation_privacy_and_join():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (10, 2))
    commands.run(rnd, "player", "talk", {"to": ["woodcutter"], "words": "Are you hurt?"})
    assert not any("Are you hurt" in t for t in rnd.perceived["hunter"])
    assert any("speaks quietly" in t for t in rnd.perceived["hunter"])
    assert any("Are you hurt" in t for t in rnd.perceived["woodcutter"])
    commands.run(rnd, "hunter", "talk", {"to": ["player"], "words": "Careful, girl."})
    conversation = state.conversations[0]
    assert conversation.participants == ["hunter", "player", "woodcutter"]
    assert any("Careful" in t for t in rnd.perceived["woodcutter"])  # a participant hears it


def test_shout_reaches_everyone_in_the_area_only():
    world, state = fresh()
    rnd = make_round(world, state)
    commands.run(rnd, "player", "talk", {"to": "everyone", "words": "He's the wolf!"})
    heard = {c for c, lines in rnd.perceived.items() if c != "player" and any("wolf" in t for t in lines)}
    assert heard == {"hunter", "innkeeper", "woodcutter"}
    assert any(q.npc == "hunter" and q.why == "reaction" for q in rnd.queue)  # a shout is alarming to him


def test_conversation_ends_when_idle_or_people_leave():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (11, 5))
    commands.run(rnd, "player", "talk", {"to": ["innkeeper"], "words": "Hello"})
    end_round(rnd)
    assert len(state.conversations) == 1
    rnd2 = make_round(world, state, number=2)
    end_round(rnd2)
    assert state.conversations == []


def test_npc_words_call_only_named_listeners():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (10, 2))
    commands.run(rnd, "player", "talk", {"to": ["woodcutter", "hunter"], "words": "Evening."})
    rnd.queue.clear()
    commands.run(rnd, "woodcutter", "talk", {"to": ["player"], "words": "E-evening."})
    assert [q.npc for q in rnd.queue] == []  # the player is not queued; the hunter was not named


# ====================================================================== beliefs, evidence, accusations


def test_one_hearsay_accusation_adds_thirty():
    world, state = fresh()
    rnd = make_round(world, state)
    claim = add_claim(rnd, "chef", "a_woodcutter_is_werewolf", "player")
    judge_claim(rnd, "chef", claim.id, "believe")
    assert state.characters["chef"].scores["woodcutter"] == 55


def test_two_speakers_make_hostile():
    world, state = fresh()
    rnd = make_round(world, state)
    for speaker in ("player", "innkeeper"):
        claim = add_claim(rnd, "chef", "a_woodcutter_is_werewolf", speaker)
        judge_claim(rnd, "chef", claim.id, "believe")
    assert label(world, state, "chef", "woodcutter") == "hostile"


def test_strong_support_makes_hostile_and_raises_the_rifle():
    world, state = fresh()
    rnd = make_round(world, state, number=2)
    place(state, "player", (12, 1))
    claim = add_claim(rnd, "hunter", "f_left_hand_bleeds", "player")
    assert state.characters["hunter"].scores["player"] == 40  # nothing paid on hearing
    judge_claim(rnd, "hunter", claim.id, "believe")
    assert any(r["kind"] == "clue" for r in rnd.records)
    assert state.characters["hunter"].scores["player"] == 10  # logical_clue -30, on believing
    assert believes(state, "hunter", "a_woodcutter_is_werewolf")
    assert state.characters["hunter"].beliefs["a_woodcutter_is_werewolf"].strong
    assert label(world, state, "hunter", "woodcutter") == "hostile"
    standoff = [s for s in state.characters["hunter"].statuses if s.name == "standoff"]
    assert standoff[0].target == "woodcutter" and standoff[0].since == 2
    assert any(n["kind"] == "standoff" for n in rnd.notices)
    assert any(q.npc == "hunter" for q in rnd.next_round)


def test_contradiction_exposes_lie_and_undoes_what_it_caused():
    world, state = fresh()
    rnd = make_round(world, state)
    lie = add_claim(rnd, "hunter", "l_chef_watches_stairs", "woodcutter")
    judge_claim(rnd, "hunter", lie.id, "believe")
    accusation = add_claim(rnd, "hunter", "a_chef_is_werewolf", "woodcutter")
    judge_claim(rnd, "hunter", accusation.id, "believe")
    assert state.characters["hunter"].scores["chef"] == 70
    truth = add_claim(rnd, "hunter", "f_chef_cooking_blood", "chef")
    judge_claim(rnd, "hunter", truth.id, "believe")
    assert not believes(state, "hunter", "l_chef_watches_stairs")
    assert state.characters["hunter"].scores["woodcutter"] == 70  # lie_exposed +30 toward the liar
    assert not believes(state, "hunter", "a_chef_is_werewolf")       # only the liar ever said it
    assert state.characters["hunter"].scores["chef"] == 40           # the +30 it caused is undone
    assert any(r["kind"] == "contradiction" for r in rnd.records)


def test_contradiction_wins_over_judgment_for_a_new_claim():
    world, state = fresh()
    rnd = make_round(world, state)
    believe(rnd, "hunter", "f_kitchen_quiet", "seen")
    claim = add_claim(rnd, "hunter", "l_noise_in_kitchen", "woodcutter")
    assert claim.exposed and claim.stance == "doubted"
    judge_claim(rnd, "hunter", claim.id, "believe")  # too late: contradiction already decided
    assert not believes(state, "hunter", "l_noise_in_kitchen")


def test_exposed_by_needs_every_listed_fact():
    world, state = fresh()
    rnd = make_round(world, state)
    claim = add_claim(rnd, "hunter", "l_axe_cut", "woodcutter")  # he holds f_shot_left_arm only
    assert not claim.exposed
    believe(rnd, "hunter", "f_left_hand_bleeds", "seen")
    assert claim.exposed


def test_doubting_a_support_undoes_the_accusation_change():
    world, state = fresh()
    rnd = make_round(world, state)
    claim = add_claim(rnd, "chef", "a_woodcutter_is_werewolf", "player")
    judge_claim(rnd, "chef", claim.id, "believe")
    doubt(rnd, "chef", "a_woodcutter_is_werewolf", "test")
    assert state.characters["chef"].scores["woodcutter"] == 25


def test_one_werewolf_choice_keeps_first_without_a_valid_reply():
    world, state = fresh()
    rnd = make_round(world, state)
    for fact in ("a_chef_is_werewolf", "a_innkeeper_is_werewolf"):
        judge_claim(rnd, "hunter", add_claim(rnd, "hunter", fact, "woodcutter").id, "believe")
    assert rnd.choices == [("hunter", "a_chef_is_werewolf", "a_innkeeper_is_werewolf")]
    resolve_choice(rnd, "hunter", "a_chef_is_werewolf", "a_innkeeper_is_werewolf", "nonsense")
    assert believes(state, "hunter", "a_chef_is_werewolf")
    assert not believes(state, "hunter", "a_innkeeper_is_werewolf")
    assert invariants(world, state) == []


def test_player_takes_in_what_she_is_told():
    world, state = fresh()
    rnd = make_round(world, state)
    add_claim(rnd, "player", "f_left_hand_bleeds", "innkeeper")
    belief = state.characters["player"].beliefs["f_left_hand_bleeds"]
    assert belief.source == "innkeeper" and not belief.strong


def test_guarded_fact_is_held_back_until_cooperative():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (11, 5))
    commands.run(rnd, "innkeeper", "talk", {"to": ["player"], "words": "His left hand was dripping."}, facts=["f_left_hand_bleeds"])
    assert "f_left_hand_bleeds" not in state.characters["player"].beliefs
    change_score(rnd, "innkeeper", "player", "test", "test", -30)
    commands.run(rnd, "innkeeper", "talk", {"to": ["player"], "words": "His left hand was dripping."}, facts=["f_left_hand_bleeds"])
    assert believes(state, "player", "f_left_hand_bleeds")


# ====================================================================== persuasion


@pytest.mark.parametrize("score,roll,success", [(0, 4, True), (0, 3, False), (25, 9, True), (25, 8, False),
                                                (45, 14, True), (45, 13, False), (120, 19, True), (120, 18, False)])
def test_persuasion_difficulty_follows_attitude(score, roll, success):
    world, state = fresh()
    state.characters["chef"].scores["player"] = score
    rnd = make_round(world, state, rolls=[roll])
    assert persuasion_roll(rnd, "player", "chef") is success  # player charisma +1
    assert ("chef" in rnd.persuaded) is success


def test_persuaded_listener_gets_the_believable_line():
    from gm.social.prompts.npc import npc_user

    world, state = fresh()
    rnd = make_round(world, state, rolls=[20])
    place(state, "player", (12, 1))
    commands.run(rnd, "player", "talk", {"to": ["hunter"], "words": "Trust me"}, facts=["a_woodcutter_is_werewolf"],
                 persuade=True)
    assert "These words sound very believable to you." in npc_user(rnd, "hunter", "addressed", "")
    assert rnd.notices[0]["kind"] == "roll"


# ====================================================================== standoff and shooting


def _hostile_hunter(rnd, target="woodcutter"):
    change_score(rnd, "hunter", target, "test", "test", 0, set_at_least=100)


def test_shoot_waits_one_round_after_the_standoff():
    world, state = fresh()
    rnd = make_round(world, state, number=2)
    _hostile_hunter(rnd)
    assert commands.check(rnd, "hunter", "shoot", {"target": "woodcutter"}).reason == "no_standoff"
    rnd3 = make_round(world, state, number=3)
    assert commands.check(rnd3, "hunter", "shoot", {"target": "woodcutter"}).ok


def test_shooting_the_dodging_wolf_wastes_the_bullet():
    world, state = fresh()
    _hostile_hunter(make_round(world, state, number=1))
    rnd = make_round(world, state, number=2)
    commands.run(rnd, "hunter", "shoot", {"target": "woodcutter"})
    assert state.ending == "wasted_bullet" and state.shots == 1 and state.characters["woodcutter"].alive


def test_shooting_the_held_wolf_is_the_hunters_night():
    world, state = fresh()
    _hostile_hunter(make_round(world, state, number=1))
    rnd = make_round(world, state, number=2)
    run_effects(Ctx(rnd=rnd, actor="player"), [{"op": "set_status", "who": "woodcutter", "name": "held_still",
                                                "rounds": 2}])
    commands.run(rnd, "hunter", "shoot", {"target": "woodcutter"})
    assert state.ending == "hunters_night" and not state.characters["woodcutter"].alive


def test_shooting_the_player_is_a_wrongful_ghost():
    world, state = fresh()
    _hostile_hunter(make_round(world, state, number=1), "player")
    rnd = make_round(world, state, number=2)
    commands.run(rnd, "hunter", "shoot", {"target": "player"})
    assert state.ending == "wrongful_ghost"


def test_shooting_an_innocent_wounds_and_wastes():
    world, state = fresh()
    _hostile_hunter(make_round(world, state, number=1), "innkeeper")
    rnd = make_round(world, state, number=2)
    commands.run(rnd, "hunter", "shoot", {"target": "innkeeper"})
    assert state.ending == "wasted_bullet" and state.characters["innkeeper"].wounded


def test_detain_needs_a_cooperative_helper():
    world, state = fresh()
    rnd = make_round(world, state)
    state.holders["rope"] = "player"
    place(state, "player", (10, 2))
    assert commands.check(rnd, "player", "detain", {"target": "woodcutter"}).reason == "no_helper"
    state.characters["innkeeper"].scores["player"] = 5
    outcome = commands.run(rnd, "player", "detain", {"target": "woodcutter"})
    assert outcome.ok
    names = {s.name for s in state.characters["woodcutter"].statuses}
    assert names == {"detained", "held_still"}


def test_gunpoint_detain_refused_toward_someone_trusted():
    world, state = fresh()
    rnd = make_round(world, state)
    state.characters["hunter"].scores["chef"] = 10
    place(state, "chef", (8, 3))
    assert commands.check(rnd, "hunter", "detain", {"target": "chef"}).reason == "attitude"
    assert commands.check(rnd, "hunter", "detain", {"target": "woodcutter"}).ok


# ====================================================================== rules and endings


def test_silver_test_reveals_the_flinch_and_the_silver_comes_back():
    world, state = fresh()
    rnd = make_round(world, state)
    state.holders["silver_cutlery"] = "player"
    place(state, "player", (10, 2))
    commands.run(rnd, "player", "give", {"item": "silver_cutlery", "target": "woodcutter"})
    assert believes(state, "hunter", "f_flinches_from_silver")
    assert state.characters["hunter"].beliefs["f_flinches_from_silver"].strong
    assert state.holders["silver_cutlery"] == "player"
    assert label(world, state, "hunter", "woodcutter") == "hostile"  # first-hand support


def test_silver_proof_clears_an_innocent_and_pleases_the_hunter():
    world, state = fresh()
    rnd = make_round(world, state)
    state.holders["silver_cutlery"] = "player"
    place(state, "player", (11, 5))
    commands.run(rnd, "player", "use", {"item": "silver_cutlery", "target": "innkeeper"})
    assert any("without flinching" in n["text"] for n in rnd.notices)
    assert state.characters["hunter"].scores["player"] == 15  # public_silver_test -25


def test_wine_to_the_wolf_is_frenzy():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (10, 2))
    commands.run(rnd, "player", "give", {"item": "blackberry_wine", "target": "woodcutter"})
    assert state.ending == "frenzy"


def test_wine_to_the_hunter_wins_him_over():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "player", (12, 1))
    commands.run(rnd, "player", "give", {"item": "blackberry_wine", "target": "hunter"})
    assert state.characters["hunter"].scores["player"] == 0
    assert "blackberry_wine" in state.characters["hunter"].received


def test_go_upstairs_needs_key_or_unlocked_stairs_and_the_room():
    world, state = fresh()
    rnd = make_round(world, state)
    place(state, "woodcutter", (13, 4))
    assert commands.check(rnd, "woodcutter", "go_upstairs", {}).reason == "fixture_state"
    state.fixtures["stairs"] = "unlocked"
    assert commands.check(rnd, "woodcutter", "go_upstairs", {}).reason == "not_known"
    believe(rnd, "woodcutter", "f_grandmother_room", "player")
    assert commands.run(rnd, "woodcutter", "go_upstairs", {}).ok
    assert any(q.npc == "hunter" and q.why == "reaction" for q in rnd.queue)  # alarming


def test_climbing_reaches_grandmother_at_the_end_of_the_next_round():
    world, state = fresh()
    rnd = make_round(world, state, number=4)
    place(state, "woodcutter", (13, 4))
    state.fixtures["stairs"] = "unlocked"
    believe(rnd, "woodcutter", "f_grandmother_room", "player")
    commands.run(rnd, "woodcutter", "go_upstairs", {})
    end_round(rnd)
    assert state.ending is None
    end_round(make_round(world, state, number=5))
    assert state.ending == "grandmother"


def test_detain_stops_the_climb():
    world, state = fresh()
    rnd = make_round(world, state, number=4)
    place(state, "woodcutter", (13, 4))
    state.fixtures["stairs"] = "unlocked"
    believe(rnd, "woodcutter", "f_grandmother_room", "player")
    commands.run(rnd, "woodcutter", "go_upstairs", {})
    commands.run(rnd, "hunter", "detain", {"target": "woodcutter"})
    end_round(rnd)
    end_round(make_round(world, state, number=5))
    assert state.ending is None


def test_blood_moon_peak_at_turn_ten():
    world, state = fresh()
    end_round(make_round(world, state, number=9))
    assert state.ending is None
    end_round(make_round(world, state, number=10))
    assert state.ending == "grandmother"


def test_unlock_by_innkeeper():
    world, state = fresh()
    rnd = make_round(world, state)
    assert commands.run(rnd, "innkeeper", "unlock", {"fixture": "stairs"}).ok
    assert state.fixtures["stairs"] == "unlocked"
    assert commands.check(rnd, "innkeeper", "unlock", {"fixture": "stairs"}).reason == "fixture_state"


# ====================================================================== invariants


def test_invariants_hold_at_start():
    world, state = fresh()
    assert invariants(world, state) == []


def test_invariant_catches_a_score_set_outside_the_log():
    world, state = fresh()
    state.characters["hunter"].scores["player"] = 0
    assert any("outside the score log" in p for p in invariants(world, state))


def test_invariant_catches_a_belief_without_a_claim():
    from gm.models.social import Belief

    world, state = fresh()
    state.characters["hunter"].beliefs["f_kitchen_quiet"] = Belief(stance="believed", source="chef", strong=False)
    assert any("no claim behind it" in p for p in invariants(world, state))


def test_invariant_catches_two_shots_and_double_turns():
    world, state = fresh()
    state.shots = 2
    problems = invariants(world, state, acted=["chef", "chef"])
    assert any("silver bullets" in p for p in problems) and any("more than once" in p for p in problems)


def test_new_state_is_built_from_data_only():
    world, _ = fresh()
    state = new_social_state(world, "x")
    assert state.holders["silver_bullet"] == "hunter" and state.fixtures["stairs"] == "locked"
    assert believes(state, "chef", "f_kitchen_quiet")


# ====================================================================== D19: guarded facts stay out of words


def _hunter_with_innkeeper():
    from gm.models.social import Conversation

    world, state = fresh()
    state.conversations.append(Conversation(id="t9", area="hall", participants=["hunter", "innkeeper", "player"],
                                            last_spoken=1))
    return world, state


def test_guarded_fact_is_kept_when_someone_in_the_conversation_is_not_trusted():
    from gm.social.prompts.npc import npc_user
    from gm.social.prompts.views import kept_facts

    world, state = _hunter_with_innkeeper()
    rnd = make_round(world, state)
    assert "f_beast_too_fast" in kept_facts(rnd, "hunter")
    briefing = npc_user(rnd, "hunter", "addressed", "test")
    shareable = briefing.split("FACTS YOU CAN SHARE: ")[1].split("\n")[0]
    assert "f_beast_too_fast" not in shareable and "KEEP TO YOURSELF" in briefing


def test_npc_reply_saying_a_kept_fact_is_sent_back_to_rewrite():
    from gm.models.social_protocol import NpcReply
    from gm.social.prompts.npc import check_npc

    world, state = _hunter_with_innkeeper()
    rnd = make_round(world, state)
    problem = check_npc(rnd, "hunter")(NpcReply(words="It is too quick to hit unless it is held still.", facts=["f_beast_too_fast"]))
    assert problem and "keep to yourself" in problem


def test_persuasion_opens_a_guarded_fact_only_to_the_persuader():
    from gm.social.conversations import guarded
    from gm.social.prompts.views import guarded_view

    world, state = fresh()
    rnd = make_round(world, state)
    rnd.persuaded_by["hunter"] = {"woodcutter"}
    assert guarded(rnd, "hunter", "f_beast_too_fast", ["player"])
    assert not guarded(rnd, "hunter", "f_beast_too_fast", ["woodcutter"])
    assert "player" not in guarded_view(rnd, "hunter")["f_beast_too_fast"]


def test_guarded_fact_said_to_a_trusted_person_reaches_the_facts_even_with_others_listening():
    """Brief: shares "only when cooperative toward the asker". Others in the conversation overhear."""
    from gm.social.conversations import guarded

    world, state = _hunter_with_innkeeper()
    state.characters["hunter"].scores["player"] = 25  # cooperative
    rnd = make_round(world, state)
    assert not guarded(rnd, "hunter", "f_beast_too_fast", ["player"])
    assert guarded(rnd, "hunter", "f_beast_too_fast", ["player", "innkeeper"])


def test_people_view_tells_detained_from_held_still():
    from gm.models.social import Status
    from gm.social.prompts.views import people

    world, state = fresh()
    state.characters["woodcutter"].statuses.append(Status(name="detained", since=1, until=2))
    rnd = make_round(world, state)
    row = next(r for r in people(rnd, "hunter") if r["id"] == "woodcutter")
    assert "dodge" in row["status"][0] and "cannot dodge" not in row["status"][0]
    state.characters["woodcutter"].statuses.append(Status(name="held_still", since=1, until=2))
    row = next(r for r in people(rnd, "hunter") if r["id"] == "woodcutter")
    assert row["status"] == ["held still (tied down: cannot dodge)"]


def test_a_shouted_persuasion_does_not_open_guarded_facts():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[20, 20, 20, 20])
    for who, pos in (("woodcutter", (8, 3)), ("hunter", (9, 3))):
        place(state, who, pos)
    from gm.social.conversations import speak
    from gm.social.primitives import Ctx

    speak(Ctx(rnd=rnd, actor="woodcutter", params={"to": "everyone", "words": "My ankle..."},
              facts=["l_sprained_ankle"], persuade=True))
    assert "hunter" in rnd.persuaded and "woodcutter" not in rnd.persuaded_by.get("hunter", set())


# ====================================================================== T1: the clue bonus cannot be farmed


def test_a_doubted_clue_pays_nothing_however_often_it_is_repeated():
    world, state = fresh()
    rnd = make_round(world, state, number=2)
    for _ in range(3):
        claim = add_claim(rnd, "hunter", "f_left_hand_bleeds", "player")
        judge_claim(rnd, "hunter", claim.id, "doubt")
    assert state.characters["hunter"].scores["player"] == 40
    assert not any(c.detector == "clue" for c in state.score_log)


def test_the_clue_bonus_is_paid_once_and_undone_when_the_clue_is_doubted():
    world, state = fresh()
    rnd = make_round(world, state, number=2)
    claim = add_claim(rnd, "hunter", "f_left_hand_bleeds", "player")
    judge_claim(rnd, "hunter", claim.id, "believe")
    again = add_claim(rnd, "hunter", "f_left_hand_bleeds", "player")
    judge_claim(rnd, "hunter", again.id, "believe")
    assert [c.cause for c in state.score_log if c.detector == "clue"] == ["f_left_hand_bleeds"]
    doubt(rnd, "hunter", "f_left_hand_bleeds", "test")
    assert all(c.undone for c in state.score_log if c.detector == "clue")


# ====================================================================== T2: guarded words are withheld


def _hunter_says(words, facts=(), to=("player",), trusted=False):
    from gm.social.conversations import speak
    from gm.social.primitives import Ctx

    world, state = _hunter_with_innkeeper()
    if trusted:
        state.characters["hunter"].scores["player"] = 25
    rnd = make_round(world, state, rolls=[10] * 6)
    speak(Ctx(rnd=rnd, actor="hunter", params={"to": list(to), "words": words}, facts=list(facts), persuade=True))
    return rnd


def test_unlisted_guarded_words_are_withheld_from_an_untrusted_listener():
    from gm.social.conversations import WITHHELD

    rnd = _hunter_says("It is too quick to hit unless it is held still.")
    line = rnd.lines[-1]
    assert line["words"] == WITHHELD and line["facts"] == []
    assert any(r["kind"] == "words_withheld" for r in rnd.records)
    assert not rnd.persuaded  # nothing was heard, so nothing persuades
    assert all("too quick" not in m.text for m in rnd.state.characters["player"].memory)


def test_guarded_words_to_a_trusted_listener_count_as_sharing_the_fact():
    rnd = _hunter_says("It is too quick to hit unless it is held still.", trusted=True)
    line = rnd.lines[-1]
    assert "too quick" in line["words"] and line["facts"] == ["f_beast_too_fast"]


def test_reply_check_sends_back_unlisted_guarded_words():
    from gm.models.social_protocol import NpcReply
    from gm.social.prompts.npc import check_npc

    world, state = _hunter_with_innkeeper()
    rnd = make_round(world, state)
    problem = check_npc(rnd, "hunter", "player")(NpcReply(command="talk", params={"to": ["player"]},
                                                        words="Too fast to hit unless you hold it."))
    assert problem and "guarded" in problem


def test_leak_check_flags_guarded_words_the_engine_did_not_accept():
    from types import SimpleNamespace

    from gm.social.leaks import check_round

    world, state = fresh()
    line = {"speaker": "hunter", "words": "Too fast to hit unless you hold it.", "facts": []}
    event = SimpleNamespace(state_after=state, narration_source="fallback", narration="", lines=[line])
    assert any("guarded f_beast_too_fast" in p for p in check_round(world, event))
    line["facts"] = ["f_beast_too_fast"]
    assert not any("guarded" in p for p in check_round(world, event))
