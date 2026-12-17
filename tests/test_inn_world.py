"""The shipped Blood Moon Inn world file (data/blood_moon.json): it loads, and each ending is reachable by the
route the story intends. Engine rules are tested on a small world in code (test_inn_rules.py), so this file
is the only one a story rewrite should have to change.
"""

from gm.models.social import Status
from gm.social import commands
from gm.social.chronicle import perceived
from gm.social.engine import invariants
from gm.social.prompts.views import kept_facts
from gm.social.round import believe, believes, change_score, label
from tests.social_support import Script, act, believe_all, fresh, make_round, play, seen

NOTHING = act("inspect", params={"target": "fireplace"})
SILVER_TEST = {"move": "woodcutter", "command": "use", "params": {"item": "silver_bullet", "target": "woodcutter"},
               "words": "Hold still."}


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
    """Pay the innkeeper for a room (he tells about the bleeding hand), then tell the hunter, who raises the
    rifle at the woodcutter."""
    player = [
        act("rent_room", move="innkeeper", params={"target": "innkeeper"}),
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
    player += [act(move="stairs"), act("detain", move="woodcutter", params={"target": "woodcutter"})]
    npcs[(3, "hunter")] = SILVER_TEST  # the silver test exposes him (D42)
    npcs[(4, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "hunters_night" and not loop.state.characters["woodcutter"].alive


def test_ending_wasted_bullet_exposed_but_free():
    player, npcs = _clue_rounds()
    player.append(NOTHING)
    npcs[(2, "hunter")] = believe_all({**SILVER_TEST, "words": "Left arm. Hold still."})
    npcs[(3, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "wasted_bullet" and loop.state.characters["woodcutter"].alive


def test_ending_died_a_man_shot_before_the_silver_test():
    player, npcs = _clue_rounds()
    player.append(NOTHING)
    npcs[(3, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "died_a_man" and not loop.state.characters["woodcutter"].alive
    assert loop.world.endings["died_a_man"].type == "mixed"


def test_ending_wrong_man_an_innocent_shot():
    world, state = fresh()
    change_score(make_round(world, state, number=1), "hunter", "chef", "test", "test", 0, set_at_least=100)
    state.characters["hunter"].statuses.append(Status(name="standoff", target="chef", since=1))
    state.characters["chef"].pos = (12, 2)  # in the hall
    rnd = make_round(world, state, number=2)
    assert commands.run(rnd, "hunter", "shoot", {"target": "chef"}).ok
    assert state.ending == "wrong_man" and not state.characters["chef"].alive and state.characters["woodcutter"].alive


def test_ending_wrongful_ghost():
    punch = {"kind": "decline", "reason": "punch the hunter", "manner": "violent"}
    loop = play(Script([punch, punch, punch, NOTHING], {(4, "hunter"): {"command": "shoot", "params": {"target": "player"}}}))
    assert loop.state.ending == "wrongful_ghost"


def test_ending_frenzy():
    loop = play(Script([act("give", move="woodcutter", params={"item": "blackberry_wine", "target": "woodcutter"})]))
    assert loop.state.ending == "frenzy"


def test_ending_moon_peak():
    loop = play(Script([NOTHING] * 10))
    assert loop.state.ending == "moon_peak" and loop.state.round == 10


# ====================================================================== the story's levers (world v3, D40)


def test_a_room_makes_the_innkeeper_cooperative_and_the_rope_waits_at_the_stairs():
    loop = play(Script([act(move="stairs"), act("rent_room", move="innkeeper", params={"target": "innkeeper"}),
                        act(move="stairs")]))
    state = loop.state
    assert state.holders["rope"] == "player"  # not on the first visit: she had no room then
    assert label(loop.world, state, "innkeeper", "player") == "cooperative"
    assert any("rope" in t for t in perceived(state.chronicle, "player"))


def test_supper_brings_the_chefs_stew():
    loop = play(Script([act("buy_supper", move="innkeeper", params={"target": "innkeeper"})]))
    assert loop.state.holders["stew"] == "player" and loop.state.holders["coin_purse"] == "innkeeper"


def test_the_innkeeper_sees_the_chef_give_stew_away():
    world, state = fresh()
    state.characters["chef"].pos = (10, 3)
    state.characters["player"].pos = (11, 3)
    from gm.social import commands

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
