"""What each prompt includes and leaves out, and what each reply check sends back. Not prompt wording.

Runs on the small world built in code (tests/rules_world.py).
"""

import json

from gm.models.social_protocol import InterpreterReply, NpcReply
from gm.social.prompts.interpreter import check_interpreter
from gm.social.prompts.narrator import RoundPassage, narrator_user
from gm.social.prompts.npc import check_npc, npc_user
from gm.social.prompts.views import claim_row, kept_facts, people
from gm.social.round import add_claim, believe, believes
from tests.rules_world import BY_KEEPER, fresh_rules, guard_with_keeper, rules_round
from tests.social_support import make_round, place

# ====================================================================== protocol


def test_null_params_mean_empty():
    reading = InterpreterReply.model_validate({"kind": "clarify", "params": None, "facts": None, "question": "Who?"})
    assert reading.params == {} and reading.facts == []


def test_an_extra_key_in_a_reply_does_not_cost_the_turn():
    assert NpcReply.model_validate({"words": "Careful, miss.", "attitudes": {"guard": "afraid"}}).words == (
        "Careful, miss.")


# ====================================================================== what characters know and see


def test_only_visible_items_show_and_as_they_look():
    _, _, rnd = rules_round()
    her = next(r for r in people(rnd, "guard") if r["id"] == "player")
    assert her["holding"] == [{"id": "medicine", "looks": "a small bottle in her bag"}]
    assert "heal" not in json.dumps(her)


def test_knowledge_comes_from_the_world_file_only():
    _, state = fresh_rules()
    assert believes(state, "player", "f_medicine_heals")
    assert not believes(state, "guard", "f_medicine_heals")


def test_guarded_fact_is_kept_until_won_over():
    world, state = fresh_rules()
    place(state, "player", BY_KEEPER)
    assert "f_bloody_hand" in kept_facts(make_round(world, state), "keeper")
    state.characters["keeper"].scores["player"] = 10  # cooperative
    assert "f_bloody_hand" not in kept_facts(make_round(world, state), "keeper")


def test_guarded_fact_is_kept_when_someone_in_the_conversation_is_not_trusted():
    world, state = guard_with_keeper()
    rnd = make_round(world, state)
    assert "f_fast" in kept_facts(rnd, "guard")
    briefing = npc_user(rnd, "guard", "addressed", "test")
    shareable = briefing.split("FACTS YOU CAN SHARE: ")[1].split("\n")[0]
    assert "f_fast" not in shareable and "KEEP TO YOURSELF" in briefing


def test_persuaded_listener_is_told_the_words_land():
    from gm.social import commands

    _, state, rnd = rules_round(rolls=[20])
    place(state, "player", (9, 2))
    commands.run(rnd, "player", "talk", {"to": ["guard"], "words": "Trust me"}, facts=["a_wolf"], persuade=True)
    assert "These words sound very believable to you." in npc_user(rnd, "guard", "addressed", "")
    assert rnd.notices[0]["kind"] == "roll"


def test_a_claim_from_someone_trusted_says_so():
    world, state = fresh_rules()
    state.characters["guard"].scores["player"] = 10
    rnd = make_round(world, state)
    add_claim(rnd, "guard", "f_medicine_heals", "player")
    assert "You trust the one who said it." in npc_user(rnd, "guard", "addressed", "test")


# ====================================================================== what backs an accusation


def test_a_bare_accusation_reads_as_bare():
    _, _, rnd = rules_round()
    row = claim_row(rnd, "guard", add_claim(rnd, "guard", "a_cook", "player"))
    assert row["evidence given"] == "none: just the accusation" and "you already know" not in row
    assert "none: just the accusation" in npc_user(rnd, "guard", "addressed", "test")


def test_an_accusation_shows_the_evidence_given_with_it_and_what_the_listener_knows():
    world, _, rnd = rules_round()
    add_claim(rnd, "guard", "f_bloody_hand", "player")
    claim = add_claim(rnd, "guard", "a_wolf", "player")
    assert claim_row(rnd, "guard", claim)["evidence given"] == [world.facts["f_bloody_hand"].text]
    believe(rnd, "guard", "f_no_limp", "inspect", strong=True)
    assert world.facts["f_no_limp"].text in claim_row(rnd, "guard", claim)["you already know"]


def test_evidence_from_another_speaker_is_not_hers():
    _, _, rnd = rules_round()
    add_claim(rnd, "guard", "f_bloody_hand", "keeper")
    claim = add_claim(rnd, "guard", "a_wolf", "player")
    assert claim_row(rnd, "guard", claim)["evidence given"] == "none: just the accusation"


def test_a_plain_fact_claim_has_no_evidence_field():
    _, _, rnd = rules_round()
    assert "evidence given" not in claim_row(rnd, "guard", add_claim(rnd, "guard", "l_cut", "wolf"))


# ====================================================================== the narrator


def test_narrator_never_sees_gestures():
    _, _, rnd = rules_round()
    rnd.lines.append({"speaker": "keeper", "to": ["player"], "listeners": ["player"], "words": "Rooms cost coin.",
                      "facts": [], "manner": "calm", "shout": False, "gesture": "eyes dart to the wolf",
                      "conversation": "t1"})
    rnd.chronicle.record("said", 'The keeper said to the hero: "Rooms cost coin."',
                         witnesses=rnd.chronicle.policy.only("keeper", "player"), actor="keeper",
                         words="Rooms cost coin.", to=["player"], told=["player"], line=0)
    passage = RoundPassage(rnd, "player")
    text = narrator_user(rnd, "x", None, passage, None)
    assert "eyes dart" not in text and "Rooms cost coin." in text and "{L1}" in text
    assert passage.render("He looks up.\n{L1}") == [
        ("prose", "He looks up."), ("line", ("The keeper (to you):", '"Rooms cost coin." [eyes dart to the wolf]'))]


# ====================================================================== reply checks


def test_interpreter_check_refuses_bad_names_and_herself():
    _, _, rnd = rules_round()
    check = check_interpreter(rnd)
    assert "character ids" in check(InterpreterReply(kind="act", lines=[{"to": ["hearth"], "words": "hi"}]))
    assert "herself" in check(InterpreterReply(kind="act", lines=[{"to": ["player"], "words": "Hello me."}]))
    assert check(InterpreterReply(kind="act", lines=[{"to": ["cook"], "words": "hi"}])) is None


def test_npc_check_refuses_its_own_id():
    _, _, rnd = rules_round()
    assert "yourself" in check_npc(rnd, "guard")(NpcReply(command="talk", params={"to": ["guard"]}, words="Hm."))


def test_reply_with_unsaid_facts_keeps_its_turn():
    _, _, rnd = rules_round()
    reply = NpcReply(command="talk", params={"to": ["player"]}, words="Step out.", facts=["f_shot_arm"])
    assert check_npc(rnd, "guard", "player")(reply) is None


def test_reply_that_skips_a_claim_is_sent_back():
    _, _, rnd = rules_round()
    add_claim(rnd, "guard", "a_cook", "player")
    check = check_npc(rnd, "guard", "player")
    assert "missing" in check(NpcReply(words="Hm."))
    assert check(NpcReply(words="Hm.", beliefs={"c1": "doubt"})) is None


def test_reply_with_no_one_to_hear_it_is_sent_back_once():
    _, _, rnd = rules_round()
    check = check_npc(rnd, "wolf")
    problem = check(NpcReply(words="A sip, please?"))
    assert problem and "your words reach no one" in problem and "'player'" in problem
    assert check(NpcReply(move="front", words="A sip, please?")) is None  # a second miss keeps the turn
    assert check_npc(rnd, "wolf")(NpcReply(move="player", words="A sip?")) is None
    assert check_npc(rnd, "wolf", "player")(NpcReply(words="A sip?")) is None


def test_words_said_with_a_deed_go_to_its_target_when_no_one_asked():
    _, _, rnd = rules_round()
    assert check_npc(rnd, "guard")(NpcReply(command="detain", params={"target": "wolf"}, words="Stay.")) is None


def test_reply_saying_a_kept_fact_is_sent_back():
    world, state = guard_with_keeper()
    rnd = make_round(world, state)
    listed = NpcReply(words="It is too quick to hit unless it is held still.", facts=["f_fast"])
    assert "keep to yourself" in check_npc(rnd, "guard")(listed)
    unlisted = NpcReply(command="talk", params={"to": ["player"]}, words="Too fast to hit unless you hold it.")
    assert "guarded" in check_npc(rnd, "guard", "player")(unlisted)


def test_gesture_that_gives_away_a_kept_fact_is_sent_back():
    _, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    check = check_npc(rnd, "keeper", "player")
    assert "gesture gives away" in check(NpcReply(words="Rooms cost coin.", gesture="glances at his bloody hand"))
    assert check(NpcReply(words="Rooms cost coin.", gesture="wipes the mug")) is None


# ====================================================================== the reply check dry-runs the plan (D37)


def test_reply_whose_command_the_engine_would_refuse_is_sent_back():
    _, state, rnd = rules_round()
    place(state, "keeper", (2, 3))  # in the back room
    problem = check_npc(rnd, "keeper")(NpcReply(command="talk", params={"to": ["guard"]}, words="Hm."))
    assert problem and problem.startswith("as things stand you cannot talk")


def test_reply_whose_walk_is_blocked_is_sent_back():
    _, state, rnd = rules_round()
    place(state, "player", (9, 3))  # every free side of the cellar door at (9, 4), diagonal included, is taken
    place(state, "cook", (8, 3))
    problem = check_npc(rnd, "wolf", "player")(NpcReply(move="cellar", words="Excuse me."))
    assert problem and "cannot walk there" in problem


def test_a_deed_is_checked_from_where_the_walk_ends():
    _, state, rnd = rules_round()
    check = check_npc(rnd, "guard", "player")
    give = {"item": "rifle", "target": "wolf"}
    assert "cannot give" in check(NpcReply(command="give", params=give))  # not next to him
    assert check(NpcReply(move="wolf", command="give", params=give)) is None  # next to him after the walk
    assert state.characters["guard"].pos == (9, 1)  # the dry run walked a copy


# ====================================================================== whom a line goes to, and why (D39)


def _line(to, basis, words="Not now.", facts=()):
    return InterpreterReply(kind="act", lines=[{"to": to, "basis": basis, "words": words, "facts": list(facts)}])


def test_named_is_the_models_call_a_reference_cannot_be_word_matched():
    _, _, rnd = rules_round()
    assert check_interpreter(rnd)(_line(["keeper"], "named", "You at the counter, give me the key!")) is None


def test_an_answer_goes_to_whoever_just_spoke_to_her():
    _, state, rnd = rules_round()
    state.recent.append({"turn": 0, "said": "hi", "time_passed": True,
                         "heard": [{"from": "keeper", "to": ["you"], "words": "Buy a room?"}]})
    check = check_interpreter(rnd)
    assert check(_line(["keeper"], "answer")) is None
    assert "said nothing to her" in check(_line(["guard"], "answer"))


def test_a_line_continues_only_with_whom_she_was_talking():
    _, state, rnd = rules_round()
    state.recent.append({"turn": 0, "said": "hi", "time_passed": True, "spoke_to": ["guard"]})
    check = check_interpreter(rnd)
    assert check(_line(["guard"], "continues")) is None
    assert "not talking with ['wolf']" in check(_line(["wolf"], "continues"))


def test_speaking_up_to_the_room_and_a_shout_go_together():
    _, _, rnd = rules_round()
    check = check_interpreter(rnd)
    assert check(_line("everyone", "room")) is None
    assert 'goes with "to": "everyone"' in check(_line(["guard"], "room"))
    assert 'its basis is "room"' in check(_line("everyone", "answer"))


def test_a_line_listing_a_fact_its_quote_does_not_say_is_sent_back():
    _, _, rnd = rules_round()
    named = {"id": "f_medicine_heals", "quote": "for my grandma"}
    problem = check_interpreter(rnd)(_line(["keeper"], "named", "It's for my grandma.", [named]))
    assert "does not say what that fact says" in problem


def test_reading_whose_walk_leaves_the_deed_out_of_reach_is_sent_back():
    # The seen case: "walk to the keeper and pay him" read as a walk to the hearth (D41).
    world, state, rnd = rules_round()
    item = next(i for i, who in state.holders.items() if who == "player")
    give = {"command": "give", "params": {"item": item, "target": "keeper"}}
    problem = check_interpreter(rnd)(InterpreterReply(kind="act", move="hearth", **give))
    assert problem and "not next to" in problem
    # Walking to the one she deals with, or not walking at all (the engine walks her up, D18), both pass.
    assert check_interpreter(rnd)(InterpreterReply(kind="act", move="keeper", **give)) is None
    assert check_interpreter(rnd)(InterpreterReply(kind="act", **give)) is None


def test_reading_refused_for_a_reason_true_of_the_world_is_not_sent_back():
    _, state, rnd = rules_round()
    unheld = next(i for i, who in state.holders.items() if who != "player")
    reply = InterpreterReply(kind="act", move="keeper", command="give", params={"item": unheld, "target": "keeper"})
    assert check_interpreter(rnd)(reply) is None  # she tries, and hears she has no such thing
