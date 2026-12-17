"""Engine rules on a small world built in code (tests/rules_world.py), so no story rewrite can break them.

Handles and refusals, every primitive, scores and detectors, perception and conversations, beliefs and
evidence, guarded facts, persuasion, the standoff and the shoot cases, world rules and invariants.
"""

from types import SimpleNamespace

import pytest

from gm.models.social import Belief, Manner, SocialWorld, Status
from gm.models.social_protocol import InterpreterReply, NpcReply, SaidFact
from gm.social import commands
from gm.social.engine import (
    apply_npc_turn,
    end_round,
    grounded,
    invariants,
    new_social_state,
    player_action,
    split_by_quote,
)
from gm.social.grid import area_of, next_to, people_in
from gm.social.hearing import talking_with
from gm.social.leaks import check_round, mentions
from gm.social.primitives import EFFECTS, REQUIREMENTS, Ctx, first_failure, run_effects
from gm.social.prompts.npc import check_npc, npc_user
from gm.social.prompts.views import kept_facts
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
from gm.social.screens import layout, scene_text
from gm.social.speech import WITHHELD, guarded, speak
from tests.rules_world import (
    BY_COOK,
    BY_GUARD,
    BY_KEEPER,
    BY_WOLF,
    fresh_rules,
    guard_with_keeper,
    rules_round,
    rules_world_data,
)
from tests.social_support import make_round, place, seen


def _verdicts(rnd, actor="player"):
    return [r for r in rnd.records if r["kind"] == "verdict" and r["actor"] == actor]


def _rolls(rnd):
    return [r for r in rnd.records if r["kind"] == "persuasion" and not r.get("already_rolled")]


# ====================================================================== world file and handles


def test_world_loads_with_every_handle_type():
    world, _ = fresh_rules()
    assert world.handle_type("guard").value == "character"
    assert world.handle_type("gift").value == "item"
    assert world.handle_type("cellar").value == "fixture"
    assert world.handle_type("f_shot_arm").value == "fact"
    assert world.handle_type("back").value == "area"
    assert world.area_of((4, 2)) == "front"  # the doorway belongs to the front room


def _rule(data, rule_id):
    return next(r for r in data["world_rules"] if r["id"] == rule_id)


def test_hidden_changes_and_self_describing_effects_need_no_look():
    data = rules_world_data()
    data["rules"]["statuses"]["rattled"] = {"hidden": True}
    _rule(data, "wolf_scares_the_fearful").pop("look")
    SocialWorld.model_validate(data)  # a hidden status is engine bookkeeping
    data = rules_world_data()
    rule = _rule(data, "wolf_scares_the_fearful")
    rule.pop("look")
    rule["then"] = [{"op": "notice", "text": "{actor} goes pale."},
                    {"op": "cases", "cases": [{"when": [], "then": rule["then"]}]}]
    SocialWorld.model_validate(data)  # the notice tells it, for every branch beside it


def test_every_effect_declares_whether_it_can_be_seen():
    from gm.social.primitives import EFFECT_SIGHT

    assert set(EFFECT_SIGHT) == set(EFFECTS)


def test_a_belief_rule_shows_its_look_to_the_room():
    from gm.social.round import believe

    world, state = fresh_rules()
    world.characters["keeper"].tags.append("fearful")
    rnd = make_round(world, state)
    believe(rnd, "keeper", "a_wolf", "test")
    assert "The keeper goes pale." in seen(rnd, "player")
    assert any(s.name == "rattled" for s in state.characters["keeper"].statuses)


# ====================================================================== memory, wants, reach (D47)


def test_a_seed_is_remembered_only_by_those_who_were_there():
    from gm.social.chronicle import perceived
    from gm.social.engine import new_social_state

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
    from gm.social.engine import aims_due, took_turn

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


def test_a_conclusion_from_clues_is_suspicion_until_proof():
    from gm.social.round import believe

    data = rules_world_data()
    _rule(data, "clue_chain")["then"][0]["strong"] = False
    world = SocialWorld.model_validate(data)
    state = fresh_rules()[1]
    rnd = make_round(world, state)
    believe(rnd, "guard", "f_bloody_hand", "player")
    wolf = state.characters["guard"].beliefs["a_wolf"]
    assert wolf.stance == "believed" and not wolf.strong  # his own shot is first-hand, but it is still a hunch
    believe(rnd, "guard", "f_flinch", "seen")
    assert state.characters["guard"].beliefs["a_wolf"].strong  # what he saw makes him sure


@pytest.mark.parametrize("change,message", [
    (lambda d: d["commands"]["move"].update(effects=[{"op": "teleport"}]), "unknown primitive 'teleport'"),
    (lambda d: d["characters"]["guard"]["commands"].append("detain_rope"), "share a name"),
    (lambda d: d["items"]["gift"].update(holder="ghost"), "holder"),
    # D46 (D43.5): nothing may happen unseen or not at all.
    (lambda d: d["commands"].update(wave={"name": "wave", "description": "Wave."}),
     "wave has no effects and no event rule reacts to it"),
    (lambda d: _rule(d, "wolf_scares_the_fearful").pop("look"), "rattled can be seen, so the rule needs a look"),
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


def test_move_walks_to_a_place_and_stops_next_to_people():
    _, state, rnd = rules_round()
    assert commands.run(rnd, "player", "move", {"to": "cook"}).ok
    pos, cook = state.characters["player"].pos, state.characters["cook"].pos
    assert abs(pos[0] - cook[0]) + abs(pos[1] - cook[1]) == 1


def test_detained_characters_cannot_move():
    _, _, rnd = rules_round()
    run_effects(Ctx(rnd=rnd, actor="guard"), [{"op": "set_status", "who": "cook", "name": "detained", "rounds": 2}])
    assert commands.check(rnd, "cook", "move", {"to": "front"}).reason == "status"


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


# ====================================================================== scores, labels and detectors


@pytest.mark.parametrize("value,expected", [(0, "cooperative"), (19, "cooperative"), (20, "trustful"),
                                            (39, "trustful"), (40, "suspicious"), (99, "suspicious"),
                                            (100, "hostile"), (150, "hostile")])
def test_score_labels(value, expected):
    world, _ = fresh_rules()
    assert world.label(value) == expected


def test_event_detector_gift_softens_the_cook():
    world, state, rnd = rules_round()
    place(state, "player", BY_COOK)
    commands.run(rnd, "player", "give", {"item": "gift", "target": "cook"})
    assert label(world, state, "cook", "player") == "cooperative"
    assert any(r["kind"] == "appraisal" and r["category"] == "gives_gift" for r in rnd.records)


def test_event_detector_gift_to_the_guard():
    _, state, rnd = rules_round()
    place(state, "player", BY_GUARD)
    commands.run(rnd, "player", "give", {"item": "medicine", "target": "guard"})
    assert state.characters["guard"].scores["player"] == 0
    assert "medicine" in state.characters["guard"].received


def test_manner_detector_only_for_perceivers():
    _, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Pay up or else"}, manner=Manner.THREATENING)
    assert state.characters["keeper"].scores["player"] == 70  # threatens_inn
    assert state.characters["cook"].scores["player"] == 25    # in the back room, perceived nothing


# ====================================================================== perception and conversations


def test_watchful_see_everything_others_only_what_is_aimed_at_them():
    _, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "give", {"item": "purse", "target": "keeper"})
    assert any("gives the purse" in t for t in seen(rnd, "guard"))  # watchful
    assert seen(rnd, "wolf") == []                                      # not watchful, not aimed at


def test_a_whisper_reaches_only_its_listener_and_the_watchful_see_it():
    _, state, rnd = rules_round()
    place(state, "player", BY_WOLF)
    commands.run(rnd, "player", "talk", {"to": ["wolf"], "words": "Are you hurt?", "volume": "whisper"})
    assert any("Are you hurt" in t for t in seen(rnd, "wolf"))
    assert not any("Are you hurt" in t for t in seen(rnd, "guard"))
    assert "The hero whispers to the wolf." in seen(rnd, "guard")  # watchful
    assert seen(rnd, "keeper") == []                                # not watchful


def test_talk_is_heard_within_three_tiles_and_seen_further_off():
    _, state, rnd = rules_round()  # the hero at (5, 3): the wolf 2 tiles off, the keeper 3, the guard 4
    commands.run(rnd, "player", "talk", {"to": ["wolf"], "words": "Are you hurt?"})
    assert any("Are you hurt" in t for t in seen(rnd, "keeper"))  # overheard: no turn
    assert "The hero talks quietly with the wolf." in seen(rnd, "guard")
    assert [q.npc for q in rnd.queue if q.why == "addressed"] == ["wolf"]


def test_two_exchanges_side_by_side_never_merge():
    world, state, rnd = rules_round()
    place(state, "player", BY_GUARD)
    commands.run(rnd, "player", "talk", {"to": ["guard"], "words": "Evening."})
    commands.run(rnd, "wolf", "talk", {"to": ["keeper"], "words": "Cold out."})
    assert talking_with(rnd, "player") == ["guard"] and talking_with(rnd, "guard") == ["player"]
    assert talking_with(rnd, "wolf") == ["keeper"]


def test_a_line_to_someone_out_of_earshot_is_said_but_does_not_reach_them():
    _, _, rnd = rules_round()  # the guard is 4 tiles from the hero
    commands.run(rnd, "player", "talk", {"to": ["guard"], "words": "Sir?"})
    assert not any("Sir?" in t for t in seen(rnd, "guard")) and not rnd.queue
    assert "The guard is too far away to hear the hero." in seen(rnd, "player")


def test_shout_reaches_everyone_in_the_area_only():
    _, _, rnd = rules_round()
    commands.run(rnd, "player", "talk", {"to": "everyone", "words": "He's the wolf!"})
    heard = {c for c in rnd.state.characters if c != "player" and any("wolf!" in t for t in seen(rnd, c))}
    assert heard == {"guard", "keeper", "wolf"}
    assert any(q.npc == "guard" and q.why == "reaction" for q in rnd.queue)  # a shout alarms him


def test_talking_with_ends_when_the_exchange_goes_quiet():
    world, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Hello"})
    rnd.chronicle.commit()
    assert talking_with(make_round(world, state, number=2), "keeper") == ["player"]  # engagement_rounds 1
    assert talking_with(make_round(world, state, number=3), "keeper") == []


def test_npc_words_call_only_named_listeners():
    _, state, rnd = rules_round()
    place(state, "player", BY_WOLF)
    commands.run(rnd, "player", "talk", {"to": ["wolf", "guard"], "words": "Evening."})
    rnd.queue.clear()
    commands.run(rnd, "wolf", "talk", {"to": ["player"], "words": "Evening."})
    assert rnd.queue == []  # the player is not queued; the guard was not named


# ====================================================================== who her lines go to


def _group(rolls=None):
    """The player next to the guard, the keeper 2 tiles off: both hear her talk."""
    _, state, rnd = rules_round(rolls=rolls)
    place(state, "player", (8, 2))
    commands.run(rnd, "player", "talk", {"to": ["keeper", "guard"], "words": "Good evening."})
    rnd.queue.clear()
    rnd.records.clear()
    return rnd


def test_each_line_goes_to_the_person_it_was_said_to():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": ["wolf"], "words": "No, sorry."},
                                                           {"to": ["keeper"], "words": "A room, please."}]))
    assert [(line["to"], line["words"]) for line in rnd.lines] == [(["wolf"], "No, sorry."),
                                                                   (["keeper"], "A room, please.")]


def test_only_the_named_listener_is_persuaded_and_takes_a_turn():
    rnd = _group(rolls=[12, 12])
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Please."}, persuade=True)
    assert [r["listener"] for r in rnd.records if r["kind"] == "persuasion"] == ["keeper"]
    assert [(q.npc, q.why) for q in rnd.queue] == [("keeper", "addressed")]


def test_overhearers_still_hear_and_remember():
    rnd = _group()
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Is the cellar open?"})
    assert any("Is the cellar open?" in t for t in seen(rnd, "guard"))


def test_naming_only_herself_addresses_nobody():
    rnd = _group(rolls=[20, 20])
    commands.run(rnd, "player", "talk", {"to": ["player"], "words": "Please help me!"}, persuade=True)
    assert not _rolls(rnd) and not rnd.queue
    assert rnd.lines[-1]["to"] == [] and not rnd.lines[-1]["everyone"]


def test_naming_someone_in_another_room_is_refused():
    _, _, rnd = rules_round(rolls=[20])
    commands.run(rnd, "player", "talk", {"to": ["cook"], "words": "Please help!"}, persuade=True)
    assert not _verdicts(rnd)[-1]["ok"] and not _rolls(rnd)


def test_an_empty_to_goes_to_her_conversation():
    _, state, rnd = rules_round(rolls=[20, 20])
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Good evening."})
    rnd.records.clear()
    rnd.queue.clear()
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": [], "words": "Can you help?", "persuade": True}]))
    assert [r["listener"] for r in _rolls(rnd)] == ["keeper"]


def test_her_unaddressed_line_with_no_conversation_is_said_to_the_room():
    _, _, rnd = rules_round(rolls=[10] * 6)
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": [], "words": "Is anyone awake?"}]))
    said = next(line for line in rnd.lines if line["speaker"] == "player")
    assert said["everyone"] and said["volume"] == "talk"  # to whoever hears her ordinary voice


# ====================================================================== her deeds and the tone of her lines


def test_her_words_and_her_deed_both_happen():
    _, state, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", move="keeper", command="give",
                                        params={"item": "purse", "target": "keeper"}, manner="friendly",
                                        lines=[{"to": ["keeper"], "words": "For my room."}]))
    assert rnd.lines[-1]["words"] == "For my room."
    assert state.holders["purse"] == "keeper"


def test_with_a_deed_her_untoned_words_are_calm():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", command="inspect", params={"target": "hearth"},
                                        manner="threatening", lines=[{"to": ["guard"], "words": "Help me!"}]))
    talk = next(r for r in rnd.records if r["kind"] == "verdict" and r["command"] == "talk")
    assert talk["manner"] == "calm"


def test_a_threat_beside_a_harmless_deed_stays_a_threat():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", command="inspect", params={"target": "hearth"}, manner="calm",
                                        lines=[{"to": ["keeper"], "words": "Open up.", "manner": "threatening"}]))
    assert {r["command"]: r["manner"] for r in _verdicts(rnd)} == {"talk": "threatening", "inspect": "calm"}
    assert any(c.npc == "keeper" and c.detector == "manner" for c in rnd.state.score_log)


def test_mixed_lines_keep_their_own_tones():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", lines=[
        {"to": ["keeper"], "words": "Thank you for the fire.", "manner": "friendly"},
        {"to": ["wolf"], "words": "Touch my bag and I scream.", "manner": "threatening"}]))
    assert [r["manner"] for r in _verdicts(rnd)] == ["friendly", "threatening"]


def test_a_line_without_a_tone_takes_the_message_tone_only_without_a_deed():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", manner="threatening",
                                        lines=[{"to": ["keeper"], "words": "Open up."}]))
    assert _verdicts(rnd)[-1]["manner"] == "threatening"


def test_several_threats_in_one_message_count_once_per_witness():
    _, _, rnd = rules_round()
    lines = [{"to": ["keeper"], "words": f"Open up {n}.", "manner": "threatening"} for n in range(3)]
    player_action(rnd, InterpreterReply(kind="act", lines=lines))
    counted = [(c.npc, c.category) for c in rnd.state.score_log if c.detector == "manner" and c.toward == "player"]
    assert counted and len(counted) == len(set(counted))
    assert any(r["kind"] == "manner_repeat" for r in rnd.records)


def test_player_command_move_walks_before_speaking():
    world, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", command="move", params={"to": "cook"},
                                        lines=[{"to": ["cook"], "words": "Any bread left?"}]))
    assert [r["command"] for r in _verdicts(rnd)] == ["move", "talk"]
    assert area_of(world, rnd.state, "player") == area_of(world, rnd.state, "cook")
    assert any(r["kind"] == "move_merged" for r in rnd.records)
    assert _verdicts(rnd)[-1]["ok"]


def test_a_second_destination_is_dropped_and_logged():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", move="guard", command="move", params={"to": "cook"}))
    assert [r["params"]["to"] for r in _verdicts(rnd)] == ["guard"]
    assert any(r["kind"] == "dropped" and "cook" in r["what"] for r in rnd.records)


# ====================================================================== NPC turns: words, deeds, audience


def test_npc_command_move_with_words_moves_then_speaks():
    world, state, rnd = rules_round()
    place(state, "player", BY_COOK)  # she waits in the back room
    apply_npc_turn(rnd, "keeper", NpcReply(command="move", params={"to": "back"}, words="I'll fetch it."), "player")
    assert [r["command"] for r in _verdicts(rnd, "keeper")] == ["move", "talk"]
    assert area_of(world, rnd.state, "keeper") == "back"


def test_words_said_after_walking_away_from_the_listener_reach_no_one():
    """D49: the walk comes first, so whoever stays behind is no longer the default listener; the check sends
    the reply back, and if it still arrives the words go unsaid (logged), never refused half-way."""
    world, state, rnd = rules_round()
    reply = NpcReply(command="move", params={"to": "back"}, words="I'll fetch it.")
    assert "reach no one" in check_npc(rnd, "keeper", "player")(reply)
    apply_npc_turn(rnd, "keeper", reply, "player")
    assert [r["command"] for r in _verdicts(rnd, "keeper")] == ["move"]
    assert any(r["kind"] == "no_audience" for r in rnd.records)


def test_npc_words_with_a_deed_are_still_said():
    _, state, rnd = rules_round()
    place(state, "guard", (7, 2))  # in reach of the wolf
    words = "Nobody moves him."
    apply_npc_turn(rnd, "guard", NpcReply(command="detain", params={"target": "wolf"}, words=words,
                                          facts=[{"id": "f_shot_arm", "quote": "Nobody moves"}]), "player")
    assert rnd.lines[-1]["words"] == words and rnd.lines[-1]["to"] == ["player"]
    assert "detained" in [x.name for x in state.characters["wolf"].statuses]


def test_words_go_to_the_person_the_npc_walked_up_to():
    _, _, rnd = rules_round(rolls=[10] * 6)
    apply_npc_turn(rnd, "wolf", NpcReply(move="player", words="A sip, please?", persuade=True), None)
    line = next(line for line in rnd.lines if line["speaker"] == "wolf")
    assert line["to"] == ["player"] and line["volume"] == "talk"
    assert not any(r["kind"] == "persuasion" and r["listener"] == "guard" for r in rnd.records)


def test_no_audience_is_none_not_a_shout():
    from gm.social.engine import default_audience

    _, _, rnd = rules_round()
    assert default_audience(rnd, "wolf", None) is None
    assert default_audience(rnd, "wolf", None, "player") == ["player"]
    assert default_audience(rnd, "wolf", "keeper", "player") == ["keeper"]  # an answer first
    assert default_audience(rnd, "guard", None, None, "wolf") == ["wolf"]
    assert default_audience(rnd, "wolf", None, "hearth") is None


def test_words_with_no_audience_go_unsaid_and_are_logged():
    _, _, rnd = rules_round()
    apply_npc_turn(rnd, "wolf", NpcReply(words="Hm."), None)
    assert not [line for line in rnd.lines if line["speaker"] == "wolf" and line["words"]]
    assert any(r["kind"] == "no_audience" for r in rnd.records)


def test_a_chosen_shout_is_still_a_shout():
    _, _, rnd = rules_round(rolls=[10] * 6)
    apply_npc_turn(rnd, "wolf", NpcReply(command="talk", params={"to": "everyone"}, words="Help!"), None)
    assert any(line["speaker"] == "wolf" and line["volume"] == "shout" for line in rnd.lines)


# ====================================================================== a fact counts only with its quote


def _quotes(facts, words):
    return split_by_quote([SaidFact.model_validate(f) for f in facts], words)


def test_quote_must_be_in_the_words():
    assert _quotes([{"id": "a_wolf", "quote": "he is the wolf"}, {"id": "f_fast"}], "You stammer too easily.") == (
        [], ["a_wolf", "f_fast"])


def test_quote_ignores_case_punctuation_and_quote_marks():
    words = "Left arm, girl — same arm his hand's bleeding from. He's the WOLF."
    assert _quotes([{"id": "a_wolf", "quote": "he's the wolf"}, {"id": "f_bloody_hand", "quote": "his hand’s bleeding"}],
                   words)[0] == ["a_wolf", "f_bloody_hand"]


def test_quote_matches_whole_words_only():
    assert _quotes([{"id": "a_player", "quote": "red"}], "The wolf covered its tracks.") == ([], ["a_player"])


def test_unquoted_npc_fact_is_dropped_and_logged_but_the_line_is_said():
    _, _, rnd = rules_round()
    words = "Step out by the fire."
    apply_npc_turn(rnd, "guard", NpcReply(command="talk", params={"to": ["player"]}, words=words,
                                          facts=[{"id": "f_shot_arm", "quote": "I shot it"}]), "player")
    assert rnd.lines[-1]["words"] == words and rnd.lines[-1]["facts"] == []
    assert any(r["kind"] == "facts_dropped" and r["reason"] == "quote not in the words" for r in rnd.records)


def test_her_fact_with_an_invented_quote_reaches_no_one():
    rnd = _group()
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": ["keeper"], "words": "May I look around?",
                                                            "facts": [{"id": "f_medicine_heals",
                                                                       "quote": "the medicine heals"}]}]))
    assert not any(c.fact == "f_medicine_heals" for s in rnd.state.characters.values() for c in s.claims)


# ====================================================================== beliefs, evidence, accusations


def test_one_hearsay_accusation_adds_thirty():
    _, state, rnd = rules_round()
    judge_claim(rnd, "cook", add_claim(rnd, "cook", "a_wolf", "player").id, "believe")
    assert state.characters["cook"].scores["wolf"] == 55


def test_two_speakers_make_hostile():
    world, state, rnd = rules_round()
    for speaker in ("player", "keeper"):
        judge_claim(rnd, "cook", add_claim(rnd, "cook", "a_wolf", speaker).id, "believe")
    assert label(world, state, "cook", "wolf") == "hostile"


def test_strong_support_makes_hostile_and_leaves_the_rifle_to_him():
    world, state, rnd = rules_round(number=2)
    place(state, "player", BY_GUARD)
    claim = add_claim(rnd, "guard", "f_bloody_hand", "player")
    assert state.characters["guard"].scores["player"] == 40  # nothing paid on hearing
    judge_claim(rnd, "guard", claim.id, "believe")
    assert any(r["kind"] == "clue" for r in rnd.records)
    assert state.characters["guard"].scores["player"] == 10  # logical_clue -30, on believing
    assert believes(state, "guard", "a_wolf") and state.characters["guard"].beliefs["a_wolf"].strong
    assert label(world, state, "guard", "wolf") == "hostile"
    assert not any(s.name == "standoff" for s in state.characters["guard"].statuses)  # D46: no engine-made deed
    # D44: the crossing itself gives no turn; his enmity is a standing aim (tested in test_inn_loop).
    assert not any(q.npc == "guard" and q.why == "reaction" for q in rnd.queue)


def test_contradiction_exposes_lie_and_undoes_what_it_caused():
    _, state, rnd = rules_round()
    judge_claim(rnd, "guard", add_claim(rnd, "guard", "l_cook_stares", "wolf").id, "believe")
    judge_claim(rnd, "guard", add_claim(rnd, "guard", "a_cook", "wolf").id, "believe")
    assert state.characters["guard"].scores["cook"] == 70
    judge_claim(rnd, "guard", add_claim(rnd, "guard", "f_cook_blood", "cook").id, "believe")
    assert not believes(state, "guard", "l_cook_stares")
    assert state.characters["guard"].scores["wolf"] == 70  # lie_exposed +30 toward the liar
    assert not believes(state, "guard", "a_cook")          # only the liar ever said it
    assert state.characters["guard"].scores["cook"] == 40  # the +30 it caused is undone
    assert any(r["kind"] == "contradiction" for r in rnd.records)


def test_contradiction_wins_over_judgment_for_a_new_claim():
    _, state, rnd = rules_round()
    believe(rnd, "guard", "f_quiet", "seen")
    claim = add_claim(rnd, "guard", "l_noise", "wolf")
    assert claim.exposed and claim.stance == "doubted"
    judge_claim(rnd, "guard", claim.id, "believe")  # too late: contradiction already decided
    assert not believes(state, "guard", "l_noise")


def test_exposed_by_needs_every_listed_fact():
    _, _, rnd = rules_round()
    claim = add_claim(rnd, "guard", "l_cut", "wolf")  # he holds f_shot_arm only
    assert not claim.exposed
    believe(rnd, "guard", "f_bloody_hand", "seen")
    assert claim.exposed


def test_doubting_a_support_undoes_the_accusation_change():
    _, state, rnd = rules_round()
    judge_claim(rnd, "cook", add_claim(rnd, "cook", "a_wolf", "player").id, "believe")
    doubt(rnd, "cook", "a_wolf", "test")
    assert state.characters["cook"].scores["wolf"] == 25


def test_one_werewolf_choice_keeps_first_without_a_valid_reply():
    world, state, rnd = rules_round()
    for fact in ("a_cook", "a_keeper"):
        judge_claim(rnd, "guard", add_claim(rnd, "guard", fact, "wolf").id, "believe")
    assert rnd.choices == [("guard", "a_cook", "a_keeper")]
    resolve_choice(rnd, "guard", "a_cook", "a_keeper", "nonsense")
    assert believes(state, "guard", "a_cook") and not believes(state, "guard", "a_keeper")
    assert invariants(world, state) == []


def test_player_takes_in_what_she_is_told():
    _, state, rnd = rules_round()
    add_claim(rnd, "player", "f_bloody_hand", "keeper")
    belief = state.characters["player"].beliefs["f_bloody_hand"]
    assert belief.source == "keeper" and not belief.strong


def test_the_players_notes_say_who_told_her():
    _, state, rnd = rules_round()
    believe(rnd, "player", "a_wolf", "guard")
    assert state.journal[-1].text == "The guard told you: The wolf is the werewolf."
    assert any(r["kind"] == "journal" for r in rnd.records)
    assert not any(r["kind"] == "belief" and r["who"] == "player" for r in rnd.records)


def test_a_lie_reads_as_a_report_in_her_notes():
    world, state, rnd = rules_round()
    believe(rnd, "player", "l_cut", "wolf")
    assert state.journal[-1].text == world.facts["l_cut"].text


def test_a_doubted_clue_pays_nothing_however_often_it_is_repeated():
    _, state, rnd = rules_round(number=2)
    for _ in range(3):
        judge_claim(rnd, "guard", add_claim(rnd, "guard", "f_bloody_hand", "player").id, "doubt")
    assert state.characters["guard"].scores["player"] == 40
    assert not any(c.detector == "clue" for c in state.score_log)


def test_the_clue_bonus_is_paid_once_and_undone_when_the_clue_is_doubted():
    _, state, rnd = rules_round(number=2)
    for _ in range(2):
        judge_claim(rnd, "guard", add_claim(rnd, "guard", "f_bloody_hand", "player").id, "believe")
    assert [c.cause for c in state.score_log if c.detector == "clue"] == ["f_bloody_hand"]
    doubt(rnd, "guard", "f_bloody_hand", "test")
    assert all(c.undone for c in state.score_log if c.detector == "clue")


# ====================================================================== guarded facts


def test_guarded_fact_is_held_back_until_cooperative():
    _, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    words = "His hand was bloody when he came in."
    whisper = {"to": ["player"], "words": words, "volume": "whisper"}  # the guard and wolf are 3 tiles off
    commands.run(rnd, "keeper", "talk", whisper, facts=["f_bloody_hand"])
    assert "f_bloody_hand" not in state.characters["player"].beliefs
    change_score(rnd, "keeper", "player", "test", "test", -30)
    commands.run(rnd, "keeper", "talk", whisper, facts=["f_bloody_hand"])
    assert believes(state, "player", "f_bloody_hand")


def test_persuasion_opens_a_guarded_fact_only_to_the_persuader():
    from gm.social.prompts.views import guarded_view

    _, _, rnd = rules_round()
    rnd.persuaded_by["guard"] = {"wolf"}
    assert guarded(rnd, "guard", "f_fast", ["player"])
    assert not guarded(rnd, "guard", "f_fast", ["wolf"])
    assert "player" not in guarded_view(rnd, "guard")["f_fast"]


def test_guarded_fact_said_to_a_trusted_person_reaches_the_facts_even_with_others_listening():
    world, state = guard_with_keeper()
    state.characters["guard"].scores["player"] = 25  # trustful
    rnd = make_round(world, state)
    assert not guarded(rnd, "guard", "f_fast", ["player"])
    assert guarded(rnd, "guard", "f_fast", ["player", "keeper"])


def test_a_shouted_persuasion_does_not_open_guarded_facts():
    _, _, rnd = rules_round(rolls=[20] * 4)
    speak(Ctx(rnd=rnd, actor="wolf", params={"to": "everyone", "words": "My hand..."}, facts=["l_cut"],
              persuade=True))
    assert "guard" in rnd.persuaded and "wolf" not in rnd.persuaded_by.get("guard", set())


def _guard_says(words, facts=(), trusted=False, volume="talk"):
    world, state = guard_with_keeper()
    if trusted:
        state.characters["guard"].scores["player"] = 25
    rnd = make_round(world, state, rolls=[10] * 6)
    speak(Ctx(rnd=rnd, actor="guard", params={"to": ["player"], "words": words, "volume": volume},
              facts=list(facts), persuade=True))
    return rnd


def test_unlisted_guarded_words_are_withheld_from_an_untrusted_listener():
    rnd = _guard_says("It is too quick to hit unless it is held still.")
    line = rnd.lines[-1]
    assert line["words"] == WITHHELD and line["facts"] == []
    assert any(r["kind"] == "words_withheld" for r in rnd.records)
    assert not rnd.persuaded  # nothing was heard, so nothing persuades
    assert all("too quick" not in t for t in seen(rnd, "player"))


def test_guarded_words_whispered_to_a_trusted_listener_count_as_sharing_the_fact():
    line = _guard_says("It is too quick to hit unless it is held still.", trusted=True, volume="whisper").lines[-1]
    assert "too quick" in line["words"] and line["facts"] == ["f_fast"]


def test_guarded_words_are_withheld_while_someone_untrusted_would_overhear():
    line = _guard_says("It is too quick to hit unless it is held still.", trusted=True).lines[-1]
    assert line["words"] == WITHHELD  # the keeper, 3 tiles off, would hear an ordinary voice (D45)


def test_leak_words_need_every_word_of_one_set():
    world, _ = fresh_rules()
    assert mentions(world, "f_fast", "Too fast to hit unless you hold it.")
    assert not mentions(world, "f_fast", "It is fast.")


def test_leak_check_flags_guarded_words_and_gestures_the_engine_did_not_accept():
    world, state = fresh_rules()
    line = {"speaker": "guard", "words": "Too fast to hit unless you hold it.", "facts": []}
    event = SimpleNamespace(state_after=state, narration_source="fallback", narration="", lines=[line])
    assert any("guarded f_fast" in p for p in check_round(world, event))
    line["facts"] = ["f_fast"]
    assert not any("guarded" in p for p in check_round(world, event))
    gesture = {"speaker": "keeper", "words": "", "facts": [], "gesture": "stares at his bloody hand"}
    event.lines = [gesture]
    assert any("gesture guarded f_bloody_hand" in p for p in check_round(world, event))


# ====================================================================== persuasion


@pytest.mark.parametrize("score,roll,success", [(0, 4, True), (0, 3, False), (25, 9, True), (25, 8, False),
                                                (45, 14, True), (45, 13, False), (120, 19, True), (120, 18, False)])
def test_persuasion_difficulty_follows_attitude(score, roll, success):
    world, state = fresh_rules()
    state.characters["cook"].scores["player"] = score
    rnd = make_round(world, state, rolls=[roll])
    assert persuasion_roll(rnd, "player", "cook") is success  # player charisma +1
    assert ("cook" in rnd.persuaded) is success


def test_one_roll_per_speaker_and_listener():
    _, _, rnd = rules_round(rolls=[5, 18])
    assert persuasion_roll(rnd, "player", "keeper") is False
    assert persuasion_roll(rnd, "player", "guard") is True
    assert persuasion_roll(rnd, "player", "keeper") is False  # reused, no new die
    assert rnd.rolls == [5, 18]


def test_four_lines_to_one_listener_roll_once():
    _, _, rnd = rules_round(rolls=[2, 3, 4, 19])
    lines = [{"to": ["keeper"], "words": f"Please, sir, {n}.", "persuade": True} for n in range(4)]
    player_action(rnd, InterpreterReply(kind="act", lines=lines))
    assert len(_rolls(rnd)) == 1 and rnd.rolls == [2]
    assert "keeper" not in rnd.persuaded
    assert sum(1 for r in rnd.records if r.get("already_rolled")) == 3


def test_a_landed_roll_reused_for_a_named_line_opens_guarded_facts():
    _, _, rnd = rules_round(rolls=[20])
    persuasion_roll(rnd, "player", "keeper", asked=False)  # a shout landed first
    assert "player" not in rnd.persuaded_by.get("keeper", set())
    persuasion_roll(rnd, "player", "keeper", asked=True)
    assert "player" in rnd.persuaded_by["keeper"]


# ====================================================================== standoff, detain and shooting


def _hostile_guard(world, state, target="wolf"):
    """The guard turned against `target` and held them at rifle point on round 1."""
    rnd = make_round(world, state, number=1)
    change_score(rnd, "guard", target, "test", "test", 0, set_at_least=100)
    assert commands.run(rnd, "guard", "detain", {"target": target}).ok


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
    _hostile_guard(world, state, target)
    rnd = make_round(world, state, number=2)
    for status, on in (("exposed", exposed), ("held_still", held)):
        if on:
            run_effects(Ctx(rnd=rnd, actor="player"), [{"op": "set_status", "who": target, "name": status}])
    commands.run(rnd, "guard", "shoot", {"target": target})
    assert state.ending == ending and state.shots == 1
    assert state.characters[target].alive is (ending == "dodged")


def test_the_silver_test_exposes_the_wolf_without_showing_it():
    from gm.social.prompts.views import people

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
    from gm.social.prompts.views import people

    world, state = fresh_rules()
    state.characters["wolf"].statuses.append(Status(name="detained", since=1, until=2))
    row = next(r for r in people(make_round(world, state), "guard") if r["id"] == "wolf")
    assert "dodge" in row["status"][0] and "cannot dodge" not in row["status"][0]
    state.characters["wolf"].statuses.append(Status(name="held_still", since=1, until=2))
    row = next(r for r in people(make_round(world, state), "guard") if r["id"] == "wolf")
    assert row["status"] == ["tied down"]  # the world's words for it (D42)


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


def test_words_said_with_the_deed_that_ends_the_night_are_still_heard():
    world, state = fresh_rules()
    _hostile_guard(world, state)
    rnd = make_round(world, state, number=2)
    run_effects(Ctx(rnd=rnd, actor="player"), [{"op": "set_status", "who": "wolf", "name": "held_still", "rounds": 2},
                                               {"op": "set_status", "who": "wolf", "name": "exposed"}])
    apply_npc_turn(rnd, "guard", NpcReply(command="shoot", params={"target": "wolf"}, words="It's done running."),
                   "player")
    assert state.ending == "good"
    assert rnd.lines[-1]["speaker"] == "guard" and rnd.lines[-1]["words"] == "It's done running."
    assert any(r["kind"] == "last_words" for r in rnd.records)
    apply_npc_turn(rnd, "keeper", NpcReply(command="talk", params={"to": ["player"]}, words="Hm."), "player")
    assert rnd.lines[-1]["speaker"] == "guard"  # a reply built before the ending is not applied...
    assert any(r["kind"] == "after_ending" and r["npc"] == "keeper" for r in rnd.records)  # ...but logged


def test_a_gunshot_is_heard_in_the_other_room():
    world, state = fresh_rules()
    _hostile_guard(world, state, "keeper")
    place(state, "player", BY_COOK)
    rnd = make_round(world, state, number=2)
    commands.run(rnd, "guard", "shoot", {"target": "keeper"})
    assert any(t == "A gunshot cracks from the front." for t in seen(rnd, "player"))
    assert any("gunshot" in t for t in seen(rnd, "cook"))
    assert not any("gunshot" in t for t in seen(rnd, "wolf"))  # in the room: sees it, no echo


def test_a_fact_with_said_with_words_is_kept_only_when_its_quote_holds_one():
    _, _, rnd = rules_round()
    named = [SaidFact(id="f_medicine_heals", quote="for my grandma")]
    assert grounded(rnd, "player", named, "It's for my grandma.") == []
    assert rnd.records[-1]["reason"] == "quote does not say it"
    said = [SaidFact(id="f_medicine_heals", quote="it heals cuts")]
    assert grounded(rnd, "player", said, "It heals cuts.") == ["f_medicine_heals"]
    other = [SaidFact(id="f_quiet", quote="all quiet")]  # no said_with: any paraphrase that is in the words
    assert grounded(rnd, "player", other, "All quiet back there.") == ["f_quiet"]


# ====================================================================== places, moods, layout (D40)


def test_an_item_lies_at_a_fixture_until_someone_walks_there():
    _, state, rnd = rules_round()
    assert commands.run(rnd, "player", "move", {"to": "stove"}).ok
    assert state.holders["lantern"] == "player"
    assert any(t == "The hero takes the lantern." for t in seen(rnd, "player"))
    assert any(r["kind"] == "arrived" and r["fixture"] == "stove" for r in rnd.records)


def test_a_fearful_character_who_believes_in_the_beast_is_rattled_and_keeps_its_secrets():
    world, state = fresh_rules()
    rnd = make_round(world, state, number=1)
    state.characters["keeper"].scores["player"] = 0  # cooperative: it would tell her
    assert kept_facts(rnd, "keeper") == []
    believe(rnd, "keeper", "a_wolf", "player")
    assert "rattled" in {s.name for s in state.characters["keeper"].statuses}
    assert kept_facts(rnd, "keeper") == ["f_bloody_hand"]
    assert "YOU FEEL: You are shaken." in npc_user(rnd, "keeper", "test", "test")
    believe(rnd, "guard", "a_wolf", "player")
    assert "rattled" not in {s.name for s in state.characters["guard"].statuses}  # not fearful


def test_a_kind_persuasion_from_someone_trusted_ends_the_mood_and_a_threat_does_not():
    for manner, calmed in (("calm", True), ("threatening", False)):
        world, state = fresh_rules()
        rnd = make_round(world, state, number=1, rolls=[20])
        state.characters["keeper"].scores["player"] = 0
        believe(rnd, "keeper", "a_wolf", "player")
        place(state, "player", BY_KEEPER)
        commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Easy now."}, persuade=True,
                     manner=Manner(manner))
        rattled = "rattled" in {s.name for s in state.characters["keeper"].statuses}
        assert rattled is not calmed, manner


def test_a_mood_wears_off_after_its_rounds():
    world, state = fresh_rules()
    believe(make_round(world, state, number=1), "keeper", "a_wolf", "player")
    end_round(make_round(world, state, number=1))
    assert "rattled" in {s.name for s in state.characters["keeper"].statuses}
    end_round(make_round(world, state, number=2))
    assert "rattled" not in {s.name for s in state.characters["keeper"].statuses}


def test_the_layout_is_told_from_where_she_stands():
    world, state = fresh_rules()
    around = layout(world, state, "player")  # at (5, 3), facing north
    assert any(e.startswith("ahead and to your right, the hearth") for e in around)
    assert "to your left, through a doorway, the back" in around
    assert "- To your left, through a doorway, the back." in scene_text(world, state, "player").splitlines()
    place(state, "player", (8, 1))
    assert "to your left, the hearth, right beside you" in layout(world, state, "player")


def test_no_one_comes_to_believe_an_accusation_about_themselves():
    world, state = fresh_rules()
    rnd = make_round(world, state, number=1)
    believe(rnd, "wolf", "f_bloody_hand", "keeper")
    believe(rnd, "wolf", "f_shot_arm", "guard")  # the clue chain concludes a_wolf for anyone else
    assert not believes(state, "wolf", "a_wolf")
    assert any(r["kind"] == "belief_skipped" for r in rnd.records)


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


def test_a_screen_notice_starts_with_a_capital():
    _, _, rnd = rules_round()
    rnd.notice("refusal", "the keeper will not take it.")
    assert rnd.notices[-1]["text"] == "The keeper will not take it."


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


def test_walking_up_to_someone_ends_in_their_room():
    """D49: the doorway (4, 2) belongs to the front room; a walk to the hero in the back room ends beside her
    inside it, not in the doorway where neither could talk to the other."""
    world, state, rnd = rules_round()
    place(state, "player", BY_COOK)
    assert commands.run(rnd, "guard", "move", {"to": "player"}).ok
    assert area_of(world, state, "guard") == "back"
    assert next_to(world, state.characters["guard"].pos, BY_COOK)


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
