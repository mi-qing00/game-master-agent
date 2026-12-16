"""Scenario 1 from play (2026-12-16) and the intro and /state changes: D21 to D26.

Each test names the problem it pins down, so a regression points back at what a player saw.
"""

import pytest

from gm.core.dice import Dice
from gm.models.social import Status
from gm.models.social_protocol import InterpreterReply, NpcReply, SaidFact
from gm.social import commands
from gm.social.engine import apply_npc_turn, player_action, split_by_quote
from gm.social.loop import SocialLoop
from gm.social.prompts.interpreter import check_interpreter
from gm.social.prompts.narrator import dialogue
from gm.social.prompts.npc import check_npc
from gm.social.round import believe
from gm.social.screens import current_objective, player_card, scene_text
from tests.social_support import Script, act, fresh, make_round

SORRY = "Sorry mister, it's for my grandma."
MAY_I = "May I go up there to look for her? She should recognize my voice."


def _two_lines(persuade: bool = True) -> dict:
    return act("talk", lines=[{"to": ["woodcutter"], "words": SORRY, "persuade": False},
                              {"to": ["innkeeper"], "words": MAY_I, "persuade": persuade}])


def _run(player: list[dict], npcs: dict | None = None, rolls: list[int] | None = None):
    world, state = fresh()
    loop = SocialLoop(world, state, Script(player, npcs or {}), dice=Dice(scripted=rolls or [10] * 20))
    return loop, loop.run_round("(scripted)").event


# ---------------------------------------------------------------- D21: one message, two people


def test_each_line_goes_to_the_person_it_was_said_to():
    _, event = _run([_two_lines()])
    player_lines = [line for line in event.lines if line["speaker"] == "player"]
    assert [(line["to"], line["words"]) for line in player_lines] == [(["woodcutter"], SORRY), (["innkeeper"], MAY_I)]


def test_interpreter_check_refuses_bad_names_in_lines():
    world, state = fresh()
    check = check_interpreter(make_round(world, state))
    assert "character ids" in check(InterpreterReply(kind="act", lines=[{"to": ["fireplace"], "words": "hi"}]))
    assert check(InterpreterReply(kind="act", lines=[{"to": ["chef"], "words": "hi"}])) is None


# ---------------------------------------------------------------- D28: speech next to a deed


def test_her_words_and_her_deed_both_happen():
    world, state = fresh()
    rnd = make_round(world, state)
    reading = InterpreterReply(kind="act", move="innkeeper", command="give",
                               params={"item": "coin_purse", "target": "innkeeper"}, manner="friendly",
                               lines=[{"to": ["innkeeper"], "words": "For my room."}])
    player_action(rnd, reading)
    assert rnd.lines[-1]["words"] == "For my room."
    assert state.holders["coin_purse"] == "innkeeper"


def test_with_a_deed_her_words_are_calm():
    # D20 again: "I tie him down. 'Hunter, help me!'" read as threatening must not provoke the helper.
    world, state = fresh()
    rnd = make_round(world, state)
    reading = InterpreterReply(kind="act", command="inspect", params={"target": "counter"}, manner="threatening",
                               lines=[{"to": ["hunter"], "words": "Hunter, help me!"}])
    player_action(rnd, reading)
    talk = next(r for r in rnd.records if r["kind"] == "verdict" and r["command"] == "talk")
    assert talk["manner"] == "calm"


def test_older_talk_shape_still_reads():
    world, state = fresh()
    rnd = make_round(world, state)
    player_action(rnd, InterpreterReply(kind="act", command="talk", params={"to": ["hunter"], "words": "Hello."}))
    assert rnd.lines[-1]["words"] == "Hello." and rnd.lines[-1]["to"] == ["hunter"]


# ---------------------------------------------------------------- D22: only the people addressed


def _group(rolls: list[int] | None = None):
    """The player, the innkeeper and the hunter in one conversation, as in scenario 1."""
    world, state = fresh()
    rnd = make_round(world, state, rolls=rolls)
    commands.run(rnd, "player", "talk", {"to": ["innkeeper", "hunter"], "words": "Good evening."})
    rnd.queue.clear()
    rnd.records.clear()
    return rnd


def test_only_the_named_listener_is_persuaded_and_takes_a_turn():
    rnd = _group(rolls=[12, 12])
    commands.run(rnd, "player", "talk", {"to": ["innkeeper"], "words": MAY_I}, persuade=True)
    assert [r["listener"] for r in rnd.records if r["kind"] == "persuasion"] == ["innkeeper"]
    assert [(q.npc, q.why) for q in rnd.queue] == [("innkeeper", "addressed")]


def test_overhearers_still_hear_and_remember():
    rnd = _group()
    commands.run(rnd, "player", "talk", {"to": ["innkeeper"], "words": MAY_I})
    assert any(MAY_I in m.text for m in rnd.state.characters["hunter"].memory)


# ---------------------------------------------------------------- D25: dialogue word for word


def test_dialogue_is_printed_verbatim_after_the_narration():
    words = "The stairs cost a copper, girl."
    _, event = _run([act("talk", params={"to": ["innkeeper"], "words": MAY_I})],
                    {(1, "innkeeper"): {"command": "talk", "params": {"to": ["player"]}, "words": words}})
    assert event.narration.startswith("The fire crackles.")
    assert f'The innkeeper (to you): "{words}"' in event.narration
    # Design review 7B: her own lines are echoed back, quoted like everyone else's, before the reply.
    assert f'You (to the innkeeper): "{MAY_I}"\nThe innkeeper (to you)' in event.narration


def test_withheld_line_reads_as_a_hesitation():
    from gm.social.conversations import WITHHELD

    world, state = fresh()
    rnd = make_round(world, state)
    line = {"speaker": "hunter", "to": ["player"], "listeners": ["player"], "words": WITHHELD, "shout": False}
    assert dialogue(rnd, [line], "player") == "The hunter starts to say something, then thinks better of it."


# ---------------------------------------------------------------- D23: a fact counts only with its quote


def _quotes(facts: list[dict], words: str) -> tuple[list[str], list[str]]:
    return split_by_quote([SaidFact.model_validate(f) for f in facts], words)


def test_quote_must_be_in_the_words():
    words = "And you, woodcutter: you stammer too easy and that cloak hides too much."
    # Scenario 1: the hunter listed an accusation and the silver lore without saying either.
    assert _quotes([{"id": "a_woodcutter_is_werewolf", "quote": "the woodcutter is the wolf"},
                    {"id": "f_silver_weakness"}], words) == ([], ["a_woodcutter_is_werewolf", "f_silver_weakness"])


def test_quote_ignores_case_punctuation_and_quote_marks():
    words = "Left arm, girl — same arm his hand's bleeding from. He's the WOLF."
    assert _quotes([{"id": "a_woodcutter_is_werewolf", "quote": "he's the wolf"},
                    {"id": "f_left_hand_bleeds", "quote": "his hand’s bleeding"}], words)[0] == [
        "a_woodcutter_is_werewolf", "f_left_hand_bleeds"]


def test_quote_matches_whole_words_only():
    assert _quotes([{"id": "a_player_is_werewolf", "quote": "red"}], "The wolf covered its tracks.") == (
        [], ["a_player_is_werewolf"])


def test_unquoted_npc_fact_is_dropped_and_logged_but_the_line_is_said():
    world, state = fresh()
    rnd = make_round(world, state)
    words = "Step out by the fire."
    apply_npc_turn(rnd, "hunter", NpcReply(command="talk", params={"to": ["player"]}, words=words,
                                           facts=[{"id": "f_silver_weakness", "quote": "silver burns them"}]),
                   "player")
    assert rnd.lines[-1]["words"] == words and rnd.lines[-1]["facts"] == []
    assert any(r["kind"] == "facts_dropped" and r["reason"] == "quote not in the words" for r in rnd.records)


def test_player_asking_to_look_for_grandmother_does_not_tell_the_room():
    # Real run, 2026-12-16: the interpreter listed f_grandmother_room for this line and everyone got a claim.
    rnd = _group()
    # Without words that say it, a model can only invent a quote, and an invented quote is not in the line.
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": ["innkeeper"], "words": MAY_I, "facts": [
        {"id": "f_grandmother_room", "quote": "she is in the second room"}]}]))
    assert not any(c.fact == "f_grandmother_room" for s in rnd.state.characters.values() for c in s.claims)


def test_npc_words_with_a_deed_are_still_said():
    # Real re-recording, round 4: the hunter detained the woodcutter and answered her; the answer was lost.
    world, state = fresh()
    rnd = make_round(world, state)
    state.characters["hunter"].pos = (9, 3)  # next to the woodcutter by the fire
    words = "Silver burns them, girl. Nobody moves him."
    apply_npc_turn(rnd, "hunter", NpcReply(command="detain", params={"target": "woodcutter"}, words=words,
                                           facts=[{"id": "f_silver_weakness", "quote": "Silver burns them"}]),
                   "player")
    assert rnd.lines[-1]["words"] == words and rnd.lines[-1]["to"] == ["player"]
    assert rnd.lines[-1]["facts"] == ["f_silver_weakness"]
    assert "detained" in [x.name for x in state.characters["woodcutter"].statuses]


def test_reply_with_unsaid_facts_keeps_its_turn():
    # Real re-recording, round 4: sending such replies back twice cost the hunter his whole turn.
    world, state = fresh()
    rnd = make_round(world, state)
    reply = NpcReply(command="talk", params={"to": ["player"]}, words="Step out by the fire.",
                     facts=["f_silver_weakness"])
    assert check_npc(rnd, "hunter", "player")(reply) is None


# ---------------------------------------------------------------- D24: less noise, fewer false alarms


def test_verdicts_on_non_claims_are_one_quiet_record():
    _, event = _run([act("talk", params={"to": ["hunter"], "words": "Hello."})],
                    {(1, "hunter"): {"words": "Hm.", "beliefs": {"a_chef_is_werewolf": "doubt",
                                                                 "a_hunter_is_werewolf": "doubt"}}})
    assert not any(r["kind"] == "dropped" for r in event.records)
    ignored = [r for r in event.records if r["kind"] == "ignored"]
    assert len(ignored) == 1 and len(ignored[0]["ids"]) == 2


def test_an_extra_key_in_a_reply_does_not_cost_the_turn():
    reply = NpcReply.model_validate({"words": "B-be careful, miss.", "attitudes": {"hunter": "afraid"}})
    assert reply.words == "B-be careful, miss."


@pytest.mark.parametrize("window,counted", [(3, 1), (0, 2)])
def test_gruff_talk_two_rounds_running_counts_once(window, counted):
    gruff = {"command": "talk", "params": {"to": ["player"]}, "words": "Keep back.", "manner": "threatening"}
    world, state = fresh()
    world.rules.manner_repeat_rounds = window
    start = state.characters["innkeeper"].scores["hunter"]
    hello = act("talk", params={"to": ["hunter", "innkeeper"], "words": "Hello."})
    loop = SocialLoop(world, state, Script([hello, hello],
                                           {(1, "hunter"): gruff, (2, "hunter"): gruff}),
                      dice=Dice(scripted=[10] * 40))
    loop.run_round("one")
    loop.run_round("two")
    assert loop.state.characters["innkeeper"].scores["hunter"] == start + 30 * counted


def test_the_players_notes_say_who_told_her():
    world, state = fresh()
    rnd = make_round(world, state)
    believe(rnd, "player", "a_woodcutter_is_werewolf", "hunter")
    assert state.journal[-1].text == "The hunter told you: The woodcutter is the werewolf."
    assert any(r["kind"] == "journal" for r in rnd.records)
    assert not any(r["kind"] == "belief" and r["who"] == "player" for r in rnd.records)


# ---------------------------------------------------------------- D26: intro scene and /state


def test_scene_names_the_people_in_sight_and_where_they_are():
    world, state = fresh()
    text = scene_text(world, state, "player")
    assert "You are in the hall, by the counter." in text
    assert "- The woodcutter, by the fireplace." in text
    assert "- The innkeeper, by the stairs." in text
    assert "Through the doorway, in the kitchen: the chef." in text
    assert "werewolf" not in text.lower()


def test_scene_follows_state():
    world, state = fresh()
    state.characters["innkeeper"].pos = (11, 5)
    state.characters["woodcutter"].statuses.append(Status(name="detained", since=1, until=2))
    assert "- The innkeeper, right beside you." in scene_text(world, state, "player")


def test_objective_follows_what_she_knows():
    world, state = fresh()
    rnd = make_round(world, state)
    assert current_objective(world, state).startswith("Find out which guest")
    believe(rnd, "player", "f_left_hand_bleeds", "innkeeper")
    assert "bleeding from his left hand" in current_objective(world, state)
    believe(rnd, "player", "a_woodcutter_is_werewolf", "hunter")  # hearsay: not sure yet
    assert "bleeding from his left hand" in current_objective(world, state)
    believe(rnd, "player", "f_shot_left_arm", "hunter", strong=True)  # completes her own clue chain
    assert current_objective(world, state).startswith("You are sure the woodcutter is the beast")


def test_wine_objective_waits_until_she_learns_the_beast_is_wounded():
    world, state = fresh()
    rnd = make_round(world, state)
    assert current_objective(world, state).startswith("Find out which guest")  # she knows the wine heals
    believe(rnd, "player", "f_shot_left_arm", "hunter")
    assert "your wine closes wounds" in current_objective(world, state)


def test_state_card_shows_carry_stats_description_and_objective():
    world, state = fresh()
    card = player_card(world, state, 1)
    assert card.startswith("Red Riding Hood: A girl in a red hooded cloak")
    assert "Charisma +1" in card and "Round 1 of 10" in card
    assert "  - blackberry wine: A dark bottle of blackberry wine." in card
    assert "Objective: Find out which guest" in card
    assert "  - the hunter: suspicious" in card


def test_a_lie_reads_as_a_report_in_her_notes():
    world, state = fresh()
    rnd = make_round(world, state)
    believe(rnd, "player", "l_chef_watches_stairs", "woodcutter")
    assert state.journal[-1].text == world.facts["l_chef_watches_stairs"].text


def test_null_params_mean_empty():
    reading = InterpreterReply.model_validate({"kind": "clarify", "params": None, "facts": None, "question": "Who?"})
    assert reading.params == {} and reading.facts == []


def test_unnamed_you_goes_to_whom_she_last_spoke_to():
    from gm.social.prompts.interpreter import interpreter_user

    loop, _ = _run([act("talk", params={"to": ["innkeeper"], "words": "For my room."})])
    assert loop.state.recent[-1]["spoke_to"] == ["innkeeper"]
    rnd = make_round(loop.world, loop.state, number=2)
    assert '"you last spoke to": ["innkeeper"]' in interpreter_user(rnd, '"What did you see?"')
