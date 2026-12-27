"""An NPC reply is written before the replies ahead of it are applied, so it is checked again just before it
takes effect (D65). On the small world built in code (tests/rules_world.py)."""

from gm.engine.models.protocol import NpcReply
from gm.engine.rules.minds import add_claim
from gm.engine.rules.steps import apply_npc_turn
from tests.rules_world import BY_COOK, fresh_rules, rules_world
from tests.social_support import Script, act, make_round, place, play, seen


def guard_round():
    """The keeper stays near the guard; the player has just left for the back room."""
    world, state = fresh_rules()
    place(state, "keeper", (8, 2))
    place(state, "player", BY_COOK)
    return state, make_round(world, state)


def test_words_go_to_the_named_people_still_here():
    state, rnd = guard_round()
    apply_npc_turn(rnd, "guard", NpcReply(words="Stay close.", to=["player", "keeper"]), None)
    assert rnd.lines[-1]["to"] == ["keeper"] and rnd.lines[-1]["words"] == "Stay close."
    assert any("Stay close." in t for t in seen(rnd, "keeper"))
    assert not any("Stay close." in t for t in seen(rnd, "player"))


def test_words_to_people_who_have_all_left_go_unsaid_and_the_speaker_learns_it():
    state, rnd = guard_round()
    apply_npc_turn(rnd, "guard", NpcReply(words="Girl!", to=["player"]), None)
    assert rnd.lines == [] and not any("Girl!" in t for t in seen(rnd, "keeper"))
    assert state.characters["guard"].last_turn.result == "your words reached no one"


def test_a_deed_still_happens_when_its_words_have_no_one_left():
    state, rnd = guard_round()
    reply = NpcReply(command="detain", params={"target": "wolf"}, words="Look, girl!", to=["player"])
    apply_npc_turn(rnd, "guard", reply, None)
    assert any(s.name == "detained" for s in state.characters["wolf"].statuses)
    assert "your words reached no one" in state.characters["guard"].last_turn.result


def test_a_refused_deed_takes_its_words_and_gesture_but_not_the_verdicts():
    state, rnd = guard_round()
    claim = add_claim(rnd, "guard", "a_wolf", "keeper")
    reply = NpcReply(command="give", params={"item": "rifle", "target": "player"}, words="Take it, quick.",
                     to=["keeper"], gesture="He holds out the rifle.", beliefs={claim.id: "believe"})
    apply_npc_turn(rnd, "guard", reply, None)
    assert rnd.lines == [] and not any("Take it" in t or "holds out" in t for t in seen(rnd, "keeper"))
    result = state.characters["guard"].last_turn.result
    assert "you could not give" in result and result.endswith("you said nothing")
    assert state.characters["guard"].beliefs["a_wolf"].stance == "believed"


def test_someone_who_died_before_their_turn_does_nothing():
    state, rnd = guard_round()
    state.characters["guard"].alive = False
    assert apply_npc_turn(rnd, "guard", NpcReply(words="Stay.", to=["keeper"], gesture="He waves."), None) == []
    assert rnd.lines == [] and seen(rnd, "keeper") == []


def test_a_listener_who_walks_out_earlier_in_the_same_wave_is_dropped_from_the_line():
    """Both answer her shout at once; the keeper's reply is applied first and takes him out of the room."""
    world = rules_world()
    loop = play(Script([act(move="guard", lines=[{"to": ["keeper", "guard"], "volume": "shout", "words": "Help!"}])], {
        (1, "keeper"): {"move": "back"},
        (1, "guard"): {"words": "Both of you, behind me.", "to": ["player", "keeper"]}}), world=world)
    said = [e for e in loop.state.chronicle if e.actor == "guard" and e.kind == "said"]
    assert said[-1].data["to"] == ["player"] and "keeper" not in said[-1].witnesses
