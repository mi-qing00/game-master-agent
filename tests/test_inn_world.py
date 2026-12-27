"""The shipped Blood Moon Inn world file (data/blood_moon.json): it loads, and each ending is reachable by the
route the story intends. Engine rules are tested on a small world in code (the test_rules_* files), so this file
is the only one a story rewrite should have to change.
"""

import json

import pytest

from gm.engine.models.world import Status
from gm.engine.prompts.views import kept_facts, people
from gm.engine.rules import commands
from gm.engine.rules.chronicle import perceived
from gm.engine.rules.minds import believe, believes, change_score, label
from gm.engine.rules.steps import invariants
from gm.frontends.cli.screens import scene_text
from tests.social_support import Script, act, believe_all, fresh, inn, make_round, play, seen

NOTHING = act("inspect", params={"target": "fireplace"})
HOLD = {"command": "detain", "params": {"target": "woodcutter"}}
SHOOT = {"command": "shoot", "params": {"target": "woodcutter"}}


def test_inn_loads_and_holds_its_invariants():
    world, state = fresh()
    assert invariants(world, state) == []
    assert world.area_of((6, 3)) == "hall"


def test_only_the_player_knows_the_wine_heals_until_told():
    world, state = fresh()
    assert believes(state, "player", "f_wine_heals") and not believes(state, "hunter", "f_wine_heals")
    rnd = make_round(world, state)
    believe(rnd, "hunter", "f_wine_heals", "player")
    assert believes(state, "hunter", "f_wine_heals_beast")  # the healing_heals_the_beast rule


def test_hunter_may_say_he_shot_it_in_the_arm_to_anyone():
    world, state = fresh()
    assert "f_shot_left_arm" not in world.characters["hunter"].guarded
    assert "f_shot_left_arm" not in kept_facts(make_round(world, state), "hunter")


def test_no_card_names_what_its_character_does_not_know():
    # A card line like "once you believe the wine heals..." hands the hunter knowledge he can leak.
    world, _ = fresh()
    assert "wine" not in world.characters["hunter"].card.model_dump_json().lower()


def test_bribe_leak_words_catch_the_bribe_not_talk_of_quiet_and_coin():
    from gm.engine.rules.leaks import mentions

    world, _ = fresh()
    assert not mentions(world, "f_innkeeper_paid_off", "Quiet means no repairs coming out of my coin.")
    assert mentions(world, "f_innkeeper_paid_off", "He slipped me coin to look the other way.")
    assert mentions(world, "f_innkeeper_paid_off", "He paid me to keep quiet.")


# ====================================================================== one scripted route per ending


def _clue_rounds():
    """Pay the innkeeper for a room (trustful: he whispers about the bleeding hand), then tell the hunter. The
    clue makes him suspect the woodcutter, no more (D47)."""
    player = [
        act("rent_room", move="innkeeper", params={"target": "innkeeper"}),
        act("talk", move="hunter", params={"to": ["hunter"], "words": "The woodcutter's hand was dripping blood."},
            facts=[{"id": "f_left_hand_bleeds", "quote": "hand was dripping blood"}], persuade=True),
    ]
    # D45: others stand within earshot of the counter, so the innkeeper whispers what he saw.
    npcs = {(1, "innkeeper"): {"command": "talk", "params": {"to": ["player"], "volume": "whisper"},
                               "facts": [{"id": "f_left_hand_bleeds", "quote": "his left hand... dripping"}],
                               "words": "Thank you, miss. I saw his left hand... dripping."},
            (2, "hunter"): believe_all({"words": "Left arm. That's where I hit it."})}
    return player, npcs


def _proof_rounds(rope=True):
    """The clue, then the proof: the rope by the stairs, the chef's silver knife from the dresser, and a cut
    on the woodcutter's skin in front of the hunter (round 5)."""
    player, npcs = _clue_rounds()
    player += [act("take", move="stairs", params={"item": "rope"})] if rope else [NOTHING]
    player += [act("take", move="dresser", params={"item": "silver_knife"}),
               act("use", move="woodcutter", params={"item": "silver_knife", "target": "woodcutter"})]
    return player, npcs


def test_the_clue_gives_suspicion_and_only_the_silver_cut_gives_certainty():
    player, npcs = _clue_rounds()
    loop = play(Script(player, npcs))
    belief = loop.state.characters["hunter"].beliefs["a_woodcutter_is_werewolf"]
    assert belief.stance == "believed" and not belief.strong
    assert label(loop.world, loop.state, "hunter", "woodcutter") != "hostile"  # he will not shoot on a hunch
    player, npcs = _proof_rounds(rope=False)
    loop = play(Script(player, npcs))
    assert loop.state.characters["hunter"].beliefs["a_woodcutter_is_werewolf"].strong
    assert label(loop.world, loop.state, "hunter", "woodcutter") == "hostile"
    assert any("coarse grey fur" in t for t in perceived(loop.state.chronicle, "hunter"))


def assert_narrated_to_the_end(loop):
    """D52: the last round is narrated up to the deed that ends the night; the narrator knows the night ends,
    even when the player is dead and saw no ending, but never gets an ending's text (shown on its screen)."""
    last = loop.llm.narrated[-1]
    assert "THE NIGHT ENDS" in last
    assert not any(e.epilogue[:40] in last for e in loop.world.endings.values())
    assert all("THE NIGHT ENDS" not in earlier for earlier in loop.llm.narrated[:-1])


def test_ending_hunters_night_held_still():
    player, npcs = _proof_rounds()
    player += [act("detain", params={"target": "woodcutter"}), NOTHING]  # the hunter, cooperative now, helps
    npcs[(6, "hunter")] = HOLD  # the rifle raised: the shot waits a round (D46)
    npcs[(7, "hunter")] = SHOOT
    loop = play(Script(player, npcs))
    assert loop.state.ending == "hunters_night" and not loop.state.characters["woodcutter"].alive
    assert_narrated_to_the_end(loop)


def test_ending_wasted_bullet_exposed_but_free():
    player, npcs = _proof_rounds(rope=False)
    player += [NOTHING, NOTHING]
    npcs[(6, "hunter")] = HOLD
    npcs[(7, "hunter")] = SHOOT
    loop = play(Script(player, npcs))
    assert loop.state.ending == "wasted_bullet" and loop.state.characters["woodcutter"].alive
    assert_narrated_to_the_end(loop)


def test_ending_died_a_man_shot_on_suspicion():
    world, state = fresh()
    change_score(make_round(world, state, number=1), "hunter", "woodcutter", "test", "test", 0, set_at_least=100)
    state.characters["woodcutter"].pos = (8, 4)  # beside the hunter; play goes on from round 2
    loop = play(Script([NOTHING, NOTHING], {(2, "hunter"): {**HOLD, "words": "Don't move."}, (3, "hunter"): SHOOT}),
                world=world, state=state)
    assert loop.state.ending == "died_a_man" and not loop.state.characters["woodcutter"].alive
    assert loop.world.endings["died_a_man"].type == "mixed"
    assert_narrated_to_the_end(loop)


def test_ending_wrong_man_an_innocent_shot():
    world, state = fresh()
    change_score(make_round(world, state, number=1), "hunter", "chef", "test", "test", 0, set_at_least=100)
    state.characters["hunter"].statuses.append(Status(name="standoff", target="chef", since=1))
    state.characters["chef"].pos = (12, 2)  # in the hall
    rnd = make_round(world, state, number=2)
    assert commands.run(rnd, "hunter", "shoot", {"target": "chef"}).ok
    assert state.ending == "wrong_man" and not state.characters["chef"].alive and state.characters["woodcutter"].alive


def test_ending_wrongful_ghost():
    """Words alone turn the rifle on her (D64: a punch no rule allows never happens). A repeated threat counts
    once in three rounds, so his patience runs out in round 7."""
    def threaten(move=None):
        return act(move=move, lines=[{"to": ["hunter"], "words": "Drop it or I cut your throat.", "manner": "threatening"}])

    loop = play(Script([threaten("hunter")] + [threaten()] * 6,
                       {(6, "hunter"): {"command": "detain", "params": {"target": "player"}},
                        (7, "hunter"): {"command": "shoot", "params": {"target": "player"}}}))
    assert loop.state.ending == "wrongful_ghost" and loop.state.round == 7
    assert_narrated_to_the_end(loop)


def test_ending_frenzy():
    loop = play(Script([act("give", move="woodcutter", params={"item": "blackberry_wine", "target": "woodcutter"})]))
    assert loop.state.ending == "frenzy"
    assert_narrated_to_the_end(loop)


def test_ending_moon_peak():
    loop = play(Script([NOTHING] * 10))
    assert loop.state.ending == "moon_peak" and loop.state.round == 10
    assert_narrated_to_the_end(loop)


# ====================================================================== the story's levers (world v3, D40)


def test_the_rope_hangs_in_plain_sight_and_is_taken_with_no_key():
    world, state = fresh()
    assert "with the rope in plain sight" in scene_text(world, state, "player")
    loop = play(Script([act(move="stairs"), act("take", params={"item": "rope"})]))
    assert loop.state.holders["rope"] == "player" and loop.state.holders["room_key"] == "innkeeper"
    assert "rope" not in scene_text(loop.world, loop.state, "player")


def test_a_room_makes_the_innkeeper_trustful_and_the_stairs_hand_her_nothing():
    loop = play(Script([act(move="stairs"), act("rent_room", move="innkeeper", params={"target": "innkeeper"}),
                        act(move="stairs")]))
    state = loop.state
    assert state.holders["rope"] == "stairs"
    assert label(loop.world, state, "innkeeper", "player") == "trustful"  # D47: a room buys gossip, not his bribe
    assert any("no night for sleeping" in t for t in perceived(state.chronicle, "player"))


def test_a_paid_room_is_a_key_she_holds_and_he_sees():
    """D51 interim: the deal lives in the present state, so the Innkeeper sees it every round, not only while
    the payment is in his window of the past; and the stairs check the key, not a hidden flag."""
    loop = play(Script([act(move="stairs"), act("rent_room", move="innkeeper", params={"target": "innkeeper"})]))
    state = loop.state
    assert state.holders["room_key"] == "player" and state.holders["coin_purse"] == "innkeeper"
    told = perceived(state.chronicle, "player")
    assert any("guest room is locked" in t for t in told)  # the first visit, before she paid
    rnd = make_round(loop.world, state, number=state.round + 1)
    row = next(p for p in people(rnd, "innkeeper") if p["id"] == "player")
    assert "room_key" in json.dumps(row["holding"])  # he sees the key in her hand
    assert not commands.check(rnd, "player", "rent_room", {"target": "innkeeper"}).ok  # no purse, no key: once


@pytest.mark.parametrize("door", ["front_door", "back_door"])
def test_leaving_is_warned_against_once_and_insisting_ends_the_night_in_the_storm(door):
    """She may leave: the first try shows her the storm and how spent she is; trying again is her choice, and
    the night ends with her frozen on the road (D51)."""
    world, state = fresh()
    first = make_round(world, state)
    assert commands.run(first, "player", "move", {"to": door}).ok
    assert commands.run(first, "player", "leave", {"door": door}).ok
    assert state.ending is None and any("the cold would have her" in t for t in seen(first, "player"))
    second = make_round(world, state, number=2)
    assert commands.run(second, "player", "leave", {"door": door}).ok
    assert state.ending == "into_the_storm" and world.endings["into_the_storm"].type == "bad"
    assert "frozen" in world.endings["into_the_storm"].epilogue


def test_leaving_twice_is_narrated_up_to_the_door():
    loop = play(Script([act("leave", move="front_door", params={"door": "front_door"}),
                        act("leave", params={"door": "front_door"})]))
    assert loop.state.ending == "into_the_storm"
    assert "walks out into the white" in loop.llm.narrated[-1]  # what led to it is hers to tell
    assert_narrated_to_the_end(loop)


def test_leave_needs_a_door_she_stands_at():
    world, state = fresh()
    rnd = make_round(world, state)
    assert not commands.check(rnd, "player", "leave", {"door": "fireplace"}).ok  # not a door
    assert not commands.check(rnd, "player", "leave", {"door": "back_door"}).ok  # the kitchen's, far off
    assert "leave" not in [world.commands[c].name for c in world.characters["hunter"].commands]


def test_the_innkeepers_secrets_are_layered():
    world, state = fresh()
    rnd = make_round(world, state)
    state.characters["innkeeper"].scores["player"] = 20  # trustful: a paying guest
    assert kept_facts(rnd, "innkeeper") == ["f_innkeeper_paid_off"]  # the hand, but not who paid him
    state.characters["innkeeper"].scores["player"] = 0  # cooperative: paid better than the woodcutter did
    assert kept_facts(rnd, "innkeeper") == []


def test_the_whole_purse_as_a_bribe_outbids_the_woodcutter():
    loop = play(Script([act("give", move="innkeeper", params={"item": "coin_purse", "target": "innkeeper"})]))
    assert label(loop.world, loop.state, "innkeeper", "player") == "cooperative"


def test_the_kitchen_clears_the_chef_and_exposes_the_scratching_lie():
    loop = play(Script([act("inspect", move="stove", params={"target": "stove"}),
                        act("inspect", move="back_door", params={"target": "back_door"})]))
    assert believes(loop.state, "player", "f_chef_cooking_blood")
    assert believes(loop.state, "player", "f_back_door_untouched")
    assert loop.world.facts["l_noise_in_kitchen"].exposed_by == ["f_back_door_untouched"]


def test_the_silver_knife_lies_in_the_dresser_and_cuts_a_man_red():
    world, state = fresh()
    state.characters["player"].pos = (2, 1)
    rnd = make_round(world, state)
    assert commands.run(rnd, "player", "take", {"item": "silver_knife"}).ok
    state.characters["chef"].pos = (3, 1)
    assert commands.run(rnd, "player", "use", {"item": "silver_knife", "target": "chef"}).ok
    assert any("bleeds red" in t for t in seen(rnd, "player"))
    assert not any(s.name == "exposed" for s in state.characters["chef"].statuses)


def test_the_bullet_proves_nothing():
    world, state = fresh()
    state.characters["woodcutter"].pos = (8, 4)
    rnd = make_round(world, state)
    assert commands.run(rnd, "hunter", "use", {"item": "silver_bullet", "target": "woodcutter"}).ok
    assert not any(s.name == "exposed" for s in state.characters["woodcutter"].statuses)


def test_the_hunter_remembers_the_talk_at_the_door():
    world, state = fresh()
    said = [e for e in state.chronicle if e.round == 0 and e.kind == "said"]
    assert said and said[0].actor == "hunter" and set(said[0].witnesses) == {"hunter", "player"}
    assert "came in after me" in perceived(state.chronicle, "hunter")[0]
    assert perceived(state.chronicle, "woodcutter") == []


def test_the_hungry_woodcutter_asks_at_most_twice():
    from gm.engine.rules.steps import aims_due, took_turn

    world, state = fresh()
    asked = []
    for number in range(1, 11):
        rnd = make_round(world, state, number=number)
        for turn in aims_due(rnd):
            if turn.npc == "woodcutter":
                took_turn(rnd, turn)
                asked.append(number)
    assert asked == [1, 3]


def test_supper_brings_the_chefs_stew():
    loop = play(Script([act("buy_supper", move="innkeeper", params={"target": "innkeeper"})]))
    assert loop.state.holders["stew"] == "player" and loop.state.holders["coin_purse"] == "innkeeper"


def test_the_innkeeper_sees_the_chef_give_stew_away():
    world, state = fresh()
    state.characters["chef"].pos = (10, 3)
    state.characters["player"].pos = (11, 3)
    from gm.engine.rules import commands

    rnd = make_round(world, state)
    assert commands.run(rnd, "chef", "give", {"item": "stew", "target": "player"}).ok
    assert any("stew" in t for t in seen(rnd, "innkeeper"))


def test_the_innkeeper_panics_at_a_beast_he_believes_in_and_keeps_his_secrets():
    world, state = fresh()
    rnd = make_round(world, state)
    state.characters["innkeeper"].scores["player"] = 0  # cooperative: he would tell her
    assert kept_facts(rnd, "innkeeper") == []
    believe(rnd, "innkeeper", "a_woodcutter_is_werewolf", "player")
    assert believes(state, "innkeeper", "f_beast_among_guests")
    assert "panicked" in {s.name for s in state.characters["innkeeper"].statuses}
    assert set(kept_facts(rnd, "innkeeper")) == {"f_left_hand_bleeds", "f_innkeeper_paid_off"}
    believe(rnd, "chef", "f_beast_among_guests", "player")
    assert not state.characters["chef"].statuses  # only the fearful panic


def test_cards_suggest_traits_and_drives_never_scripts():
    """User's rule: cards and aims hold general characteristics and initiatives. A conditional line ("if you
    ..., then ...") is a script, and often hands the character knowledge it should not have yet."""
    import re

    world, _ = fresh()
    script = re.compile(r"\b(if|unless|whenever|once you|when you|when they|then you)\b", re.IGNORECASE)
    found = []
    for cid, d in world.characters.items():
        texts = [*(d.card.model_dump().values() if d.card else []), *[a.goal for a in d.aims]]
        for text in texts:
            for line in text.values() if isinstance(text, dict) else [text]:
                if script.search(line):
                    found.append((cid, line))
    assert found == []


def test_a_third_clue_makes_the_hunter_sure_without_silver():
    world, state = fresh()
    rnd = make_round(world, state)
    believe(rnd, "hunter", "f_left_hand_bleeds", "player")
    assert not state.characters["hunter"].beliefs["a_woodcutter_is_werewolf"].strong
    believe(rnd, "hunter", "f_walks_without_limp", "player")
    assert state.characters["hunter"].beliefs["a_woodcutter_is_werewolf"].strong


def test_taking_the_knife_walks_her_to_the_dresser_and_a_walk_to_the_room_is_sent_back():
    """Sample run (D49): "go into the kitchen and take the knife" read as move kitchen + take, which left her
    out of reach of the drawer. The reading contradicts itself, so it goes back; the hint drops the walk and does
    not name the drawer she cannot see into (D53, D64). With no walk the engine walks her there first."""
    from gm.engine.models.protocol import InterpreterReply
    from gm.engine.prompts.interpreter import check_interpreter

    world, state = fresh()
    problem = check_interpreter(make_round(world, state))(
        InterpreterReply(kind="act", move="kitchen", command="take", params={"item": "silver_knife"}))
    assert problem and "change or drop move" in problem and "dresser" not in problem
    loop = play(Script([act("take", params={"item": "silver_knife"})]))
    assert loop.state.holders["silver_knife"] == "player"


def test_the_hunter_dreads_the_moon_from_round_seven():
    """User call (D49): as the peak nears, a beast loose is the greater danger, and shooting without proof
    starts to feel like the smaller harm. A mood the engine starts; what he does with it is his."""
    from gm.engine.rules.minds import moods_of
    from gm.engine.rules.steps import end_round

    world, state = fresh()
    for number in (5, 6):
        rnd = make_round(world, state, number=number)
        end_round(rnd)
        assert ("moon_dread" in moods_of(rnd, "hunter")) == (number == 6)
    assert "shot" in world.rules.moods["moon_dread"].feeling or "bullet" in world.rules.moods["moon_dread"].feeling


def test_one_word_of_a_place_name_does_not_place_a_character():
    """Review: "on the back of his hand" was refused as naming the back door. A place is named whole."""
    import json

    import pytest

    from gm.engine.models.world import SocialWorld
    from tests.social_support import INN_PATH

    data = json.loads(INN_PATH.read_text())
    data["characters"]["woodcutter"]["card"]["appearance"] = "A big man with a scar on the back of his hand."
    SocialWorld.model_validate(data)
    data["characters"]["woodcutter"]["card"]["appearance"] = "A big man waiting by the back door."
    with pytest.raises(ValueError, match="places them"):
        SocialWorld.model_validate(data)


# ====================================================================== refusals say what would work (D53)


def test_the_chef_is_told_he_cannot_fetch_what_he_does_not_hold():
    world, state = fresh()
    rnd = make_round(world, state)
    verdict = commands.check(rnd, "chef", "give", {"item": "silver_knife", "target": "player"})
    assert not verdict.ok and "no way to pick things up" in verdict.message


def test_her_refusal_says_take_it_first_without_giving_away_where_it_lies():
    world, state = fresh()
    rnd = make_round(world, state)
    verdict = commands.check(rnd, "player", "give", {"item": "silver_knife", "target": "hunter"})
    assert "take it first" in verdict.message and "dresser" not in verdict.message


def test_a_visible_item_in_someones_hands_is_named_as_theirs():
    world, state = fresh()
    rnd = make_round(world, state)
    verdict = commands.check(rnd, "player", "give", {"item": "rifle", "target": "hunter"})
    assert "in the Hunter's hands" in verdict.message


def test_every_remedy_belongs_to_a_requirement():
    from gm.engine.rules.primitives import REMEDIES, REQUIREMENTS

    assert set(REMEDIES) <= set(REQUIREMENTS)


def test_an_npc_is_told_its_last_turn_and_what_came_of_it():
    from gm.engine.models.protocol import NpcReply
    from gm.engine.prompts.npc import npc_user
    from gm.engine.rules.steps import apply_npc_turn

    world, state = fresh()
    rnd = make_round(world, state)
    reply = NpcReply(intent="lend her my knife", command="give", params={"item": "silver_knife", "target": "player"})
    apply_npc_turn(rnd, "chef", reply, "player")
    last = state.characters["chef"].last_turn
    assert last.intent == "lend her my knife" and "could not give" in last.result
    briefing = npc_user(make_round(world, state, number=2), "chef", "reaction", "")
    assert "YOUR LAST TURN (round 1): you meant: lend her my knife." in briefing
    assert "no way to pick things up" in briefing


def test_the_agreement_eval_compares_the_turn_and_witness_verdicts_by_fact():
    """D54: the eval's plumbing, offline: both paths see the same claim, and verdicts are compared by fact."""
    from gm.agents.client import ModelReply
    from gm.engine.evals.evals import agreement_cases, run_agreement
    from tests.social_support import pending_ids

    class Doubter:
        model = "scripted"

        def reply_for(self, key, messages, role):
            verdicts = {c: "doubt" for c in pending_ids(messages)}
            return ModelReply(text=json.dumps({"beliefs": verdicts}))

    case = next(s for s in agreement_cases() if s.id == "unsupported_accusation")
    result = run_agreement(Doubter(), inn(), case)
    assert result["pass"] and result["turn"] == result["witness"] and result["turn"]


def test_every_judgment_case_gets_the_reason_play_would_give_not_its_description():
    """The case's description is for the report: it can carry the expected answer, so the NPC never sees it."""
    from gm.engine.evals.evals import SITUATIONS, _situation_round, play_reason

    world = inn()
    for s in SITUATIONS:
        why, detail, _ = play_reason(_situation_round(world, s), s)
        assert why in ("addressed", "reaction", "aim") and detail and s.describe not in detail, s.id
