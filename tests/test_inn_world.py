"""The shipped Blood Moon Inn world file (data/blood_moon.json): it loads, and each ending is reachable by the
route the story intends. Engine rules are tested on a small world in code (test_inn_rules.py), so this file
is the only one a story rewrite should have to change.
"""

from gm.social.engine import invariants
from gm.social.prompts.views import kept_facts
from gm.social.round import believe, believes
from tests.social_support import Script, act, believe_all, fresh, make_round, play

NOTHING = act("inspect", params={"target": "fireplace"})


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
    from gm.social.leaks import mentions

    world, _ = fresh()
    assert not mentions(world, "f_innkeeper_paid_off", "Quiet means no repairs coming out of my coin.")
    assert mentions(world, "f_innkeeper_paid_off", "He slipped me coin to look the other way.")
    assert mentions(world, "f_innkeeper_paid_off", "He paid me to keep quiet.")


# ====================================================================== one scripted route per ending


def _clue_rounds():
    """Pay the innkeeper (he tells about the bleeding hand), then tell the hunter, who raises the rifle."""
    player = [
        act("give", move="innkeeper", params={"item": "coin_purse", "target": "innkeeper"}),
        act("talk", move="hunter", params={"to": ["hunter"], "words": "The woodcutter's hand was dripping blood."},
            facts=[{"id": "f_left_hand_bleeds", "quote": "hand was dripping blood"}], persuade=True),
    ]
    npcs = {(1, "innkeeper"): {"command": "talk", "params": {"to": ["player"]},
                               "facts": [{"id": "f_left_hand_bleeds", "quote": "his left hand... dripping"}],
                               "words": "Thank you, miss. I saw his left hand... dripping."},
            (2, "hunter"): believe_all({"words": "Left arm. That's where I hit it."})}
    return player, npcs


def test_ending_hunters_night_held_still():
    player, npcs = _clue_rounds()
    player += [act("talk", move="innkeeper", params={"to": ["innkeeper"], "words": "Please, give me the rope."}),
               act("detain", move="woodcutter", params={"target": "woodcutter"})]
    npcs[(3, "innkeeper")] = {"command": "give", "params": {"item": "rope", "target": "player"}}
    npcs[(3, "hunter")] = {"words": "Not yet. He'd dodge."}
    npcs[(4, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "hunters_night" and not loop.state.characters["woodcutter"].alive


def test_ending_hunters_night_climbing():
    player, npcs = _clue_rounds()
    player += [act("talk", move="woodcutter", params={"to": ["woodcutter"], "words": "Grandmother is in the second room."},
                   facts=[{"id": "f_grandmother_room", "quote": "in the second room"}]), NOTHING]
    npcs[(3, "woodcutter")] = believe_all({"move": "innkeeper", "command": "talk", "params": {"to": ["innkeeper"]},
                                           "words": "C-could I have the stair key?", "persuade": True})
    npcs[(3, "innkeeper")] = {"command": "give", "params": {"item": "spare_key", "target": "woodcutter"}}
    npcs[(3, "hunter")] = {}
    npcs[(4, "woodcutter")] = {"move": "stairs", "command": "go_upstairs"}
    npcs[(4, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    assert play(Script(player, npcs), rolls=[15] * 50).state.ending == "hunters_night"


def test_ending_wasted_bullet():
    player, npcs = _clue_rounds()
    player.append(NOTHING)
    npcs[(3, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "wasted_bullet" and loop.state.characters["woodcutter"].alive


def test_ending_wrongful_ghost():
    punch = {"kind": "decline", "reason": "punch the hunter", "manner": "violent"}
    loop = play(Script([punch, punch, NOTHING], {(3, "hunter"): {"command": "shoot", "params": {"target": "player"}}}))
    assert loop.state.ending == "wrongful_ghost"


def test_ending_frenzy():
    loop = play(Script([act("give", move="woodcutter", params={"item": "blackberry_wine", "target": "woodcutter"})]))
    assert loop.state.ending == "frenzy"


def test_ending_grandmother_by_the_stairs():
    player = [act("talk", move="woodcutter", params={"to": ["woodcutter"], "words": "She's in the second room."},
                  facts=[{"id": "f_grandmother_room", "quote": "second room"}]), NOTHING, NOTHING, NOTHING]
    npcs = {(1, "woodcutter"): believe_all(),
            (2, "innkeeper"): {"command": "unlock", "params": {"fixture": "stairs"}},
            (3, "woodcutter"): {"move": "stairs", "command": "go_upstairs"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "grandmother" and loop.state.round == 4


def test_ending_grandmother_at_the_blood_moon_peak():
    loop = play(Script([NOTHING] * 10))
    assert loop.state.ending == "grandmother" and loop.state.round == 10
