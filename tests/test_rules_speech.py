"""Words and deeds in one turn, on the small world built in code: her deed and the tone of her lines, NPC
words with a deed, words that reach no one, and facts that count only with their quote (D23).
"""

from gm.engine.models.protocol import InterpreterReply, NpcReply, SaidFact
from gm.engine.prompts.npc import check_npc
from gm.engine.rules.grid import area_of
from gm.engine.rules.primitives import Ctx, run_effects
from gm.engine.rules.steps import (
    apply_npc_turn,
    grounded,
    player_action,
    split_by_quote,
)
from tests.rules_world import (
    BY_COOK,
    fresh_rules,
    group_round,
    hostile_guard,
    rules_round,
)
from tests.social_support import make_round, place, verdicts


def _quotes(facts, words):
    return split_by_quote([SaidFact.model_validate(f) for f in facts], words)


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
    assert {r["command"]: r["manner"] for r in verdicts(rnd)} == {"talk": "threatening", "inspect": "calm"}
    assert any(c.npc == "keeper" and c.detector == "manner" for c in rnd.state.score_log)


def test_mixed_lines_keep_their_own_tones():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", lines=[
        {"to": ["keeper"], "words": "Thank you for the fire.", "manner": "friendly"},
        {"to": ["wolf"], "words": "Touch my bag and I scream.", "manner": "threatening"}]))
    assert [r["manner"] for r in verdicts(rnd)] == ["friendly", "threatening"]


def test_a_line_without_a_tone_takes_the_message_tone_only_without_a_deed():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", manner="threatening",
                                        lines=[{"to": ["keeper"], "words": "Open up."}]))
    assert verdicts(rnd)[-1]["manner"] == "threatening"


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
    assert [r["command"] for r in verdicts(rnd)] == ["move", "talk"]
    assert area_of(world, rnd.state, "player") == area_of(world, rnd.state, "cook")
    assert any(r["kind"] == "move_merged" for r in rnd.records)
    assert verdicts(rnd)[-1]["ok"]


def test_a_second_destination_is_dropped_and_logged():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", move="guard", command="move", params={"to": "cook"}))
    assert [r["params"]["to"] for r in verdicts(rnd)] == ["guard"]
    assert any(r["kind"] == "dropped" and "cook" in r["what"] for r in rnd.records)


# ====================================================================== NPC turns: words, deeds, audience


def test_npc_command_move_with_words_moves_then_speaks():
    world, state, rnd = rules_round()
    place(state, "player", BY_COOK)  # she waits in the back room
    apply_npc_turn(rnd, "keeper", NpcReply(command="move", params={"to": "back"}, words="I'll fetch it."), "player")
    assert [r["command"] for r in verdicts(rnd, "keeper")] == ["move", "talk"]
    assert area_of(world, rnd.state, "keeper") == "back"


def test_words_said_after_walking_away_from_the_listener_reach_no_one():
    """D49: the walk comes first, so whoever stays behind is no longer the default listener; the check sends
    the reply back, and if it still arrives the words go unsaid (logged), never refused half-way."""
    world, state, rnd = rules_round()
    reply = NpcReply(command="move", params={"to": "back"}, words="I'll fetch it.")
    assert "go to no one" in check_npc(rnd, "keeper", "player")(reply)
    apply_npc_turn(rnd, "keeper", reply, "player")
    assert [r["command"] for r in verdicts(rnd, "keeper")] == ["move"]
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
    from gm.engine.rules.steps import default_audience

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
    rnd = group_round()
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": ["keeper"], "words": "May I look around?",
                                                            "facts": [{"id": "f_medicine_heals",
                                                                       "quote": "the medicine heals"}]}]))
    assert not any(c.fact == "f_medicine_heals" for s in rnd.state.characters.values() for c in s.claims)


def test_words_said_with_the_deed_that_ends_the_night_are_still_heard():
    world, state = fresh_rules()
    hostile_guard(world, state)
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


def test_a_fact_with_said_with_words_is_kept_only_when_its_quote_holds_one():
    _, _, rnd = rules_round()
    named = [SaidFact(id="f_medicine_heals", quote="for my grandma")]
    assert grounded(rnd, "player", named, "It's for my grandma.") == []
    assert rnd.records[-1]["reason"] == "quote does not say it"
    said = [SaidFact(id="f_medicine_heals", quote="it heals cuts")]
    assert grounded(rnd, "player", said, "It heals cuts.") == ["f_medicine_heals"]
    other = [SaidFact(id="f_quiet", quote="all quiet")]  # no said_with: any paraphrase that is in the words
    assert grounded(rnd, "player", other, "All quiet back there.") == ["f_quiet"]


# ====================================================================== one way to speak (D53)


def test_npc_words_go_to_whom_its_reply_names():
    _, _, rnd = rules_round(rolls=[10] * 6)
    apply_npc_turn(rnd, "wolf", NpcReply(words="Evening.", to=["player"]), None)
    line = next(line for line in rnd.lines if line["speaker"] == "wolf")
    assert line["to"] == ["player"] and line["volume"] == "talk"


def test_npc_words_to_everyone_are_a_shout():
    _, _, rnd = rules_round(rolls=[10] * 6)
    apply_npc_turn(rnd, "wolf", NpcReply(words="Help!", to="everyone"), None)
    assert any(line["speaker"] == "wolf" and line["volume"] == "shout" for line in rnd.lines)


def test_named_listener_wins_over_the_default():
    _, _, rnd = rules_round(rolls=[10] * 6)
    apply_npc_turn(rnd, "guard", NpcReply(words="You, stay.", to=["wolf"]), "player")
    line = next(line for line in rnd.lines if line["speaker"] == "guard")
    assert line["to"] == ["wolf"]


def test_the_npc_check_refuses_a_to_naming_no_one_real_or_itself():
    _, _, rnd = rules_round()
    check = check_npc(rnd, "wolf", None)
    assert "not people" in check(NpcReply(words="Hi.", to=["ghost"]))
    assert "yourself" in check(NpcReply(words="Hi.", to=["wolf"]))


def test_the_briefing_names_the_default_listener():
    from gm.engine.prompts.npc import npc_user

    _, _, rnd = rules_round()
    assert 'YOUR WORDS GO TO (when "to" is null): ["player"]' in npc_user(rnd, "guard", "addressed", "", "player")
    assert "no one yet" in npc_user(rnd, "wolf", "reaction", "")


def test_the_npc_menu_does_not_offer_speech_as_a_command():
    from gm.engine.prompts.npc import npc_system

    _, _, rnd = rules_round()
    assert "- talk(" not in npc_system(rnd, "guard")


def test_the_npc_check_reports_every_problem_at_once():
    from gm.engine.models.protocol import Judgment

    _, _, rnd = rules_round()
    problem = check_npc(rnd, "wolf", "player")(NpcReply(words="Hi.", facts=[{"id": "f_nope", "quote": "Hi"}],
                                                        judgments=[Judgment(category="grudge", toward="player")]))
    assert problem.startswith("2 problems") and "f_nope" in problem and "grudge" in problem
