"""NPC reactions that make sense (D32-D35): the scenario-2 run, where the woodcutter's plea became a shout, the
hunter knew what the wine does, and the innkeeper's glance gave his secret away.

Each test names what a player saw go wrong before the fix.
"""

import json

from gm.core.dice import Dice
from gm.core.harness import RecordedClient
from gm.core.judge import ReactionVerdict, flags, judge_turn, judge_user
from gm.models.social_protocol import NpcReply
from gm.social import commands
from gm.social.engine import apply_npc_turn, default_audience, new_social_state
from gm.social.leaks import check_round
from gm.social.loop import SocialLoop
from gm.social.prompts.narrator import dialogue_lines, narrator_user
from gm.social.prompts.npc import check_npc, npc_system, npc_user
from gm.social.prompts.views import claim_row, kept_facts, people
from gm.social.review import engine_note, npc_turns, report
from gm.social.round import add_claim, believe, believes
from tests.social_support import Script, act, fresh, inn, make_round, place

ASK = "I heard there is a werewolf here."
PLEA = "M-miss... I turned my ankle. A sip of that wine, p-please?"


def _shouts(rnd, who):
    return [line for line in rnd.lines if line["speaker"] == who and line["shout"]]


# ---------------------------------------------------------------- world: what each character knows and sees


def test_only_the_wine_shows_and_it_shows_as_a_bottle_not_a_cure():
    # Before: every NPC saw "holding": ["cake", "blackberry_wine", "coin_purse"].
    world, state = fresh()
    rnd = make_round(world, state)
    her = next(r for r in people(rnd, "hunter") if r["id"] == "player")
    assert her["holding"] == [{"id": "blackberry_wine", "looks": "a dark bottle sticking out of her basket"}]
    assert "heal" not in json.dumps(her)


def test_she_knows_the_wine_heals_and_the_hunter_does_not():
    world, state = fresh()
    assert believes(state, "player", "f_wine_heals")
    assert not believes(state, "hunter", "f_wine_heals")
    assert "f_wine_frenzy" not in world.facts


def test_hunter_card_says_nothing_about_the_wine():
    # A card line like "once you believe the wine heals..." hands him knowledge he can leak before he is told.
    world, state = fresh()
    card = world.characters["hunter"].card
    assert "wine" not in json.dumps(card.model_dump()).lower()
    assert "before it runs off and heals" in card.goal


def test_told_the_wine_heals_the_hunter_concludes_it_would_heal_the_beast():
    world, state = fresh()
    rnd = make_round(world, state)
    believe(rnd, "hunter", "f_wine_heals", "player")
    assert believes(state, "hunter", "f_wine_heals_beast")
    assert any(r["kind"] == "rule" and r["rule"] == "healing_heals_the_beast" for r in rnd.records)


def test_hunter_may_say_he_shot_it_in_the_arm_to_anyone():
    world, state = fresh()
    rnd = make_round(world, state)
    assert "f_shot_left_arm" not in world.characters["hunter"].guarded
    assert "f_shot_left_arm" not in kept_facts(rnd, "hunter")


def test_innkeeper_keeps_the_bribe_until_won_over():
    world, state = fresh()
    place(state, "player", (11, 5))
    rnd = make_round(world, state)
    assert "f_innkeeper_paid_off" in kept_facts(rnd, "innkeeper")
    state.characters["innkeeper"].scores["player"] = 10  # cooperative
    assert "f_innkeeper_paid_off" not in kept_facts(make_round(world, state), "innkeeper")


def test_innkeeper_card_gives_a_motive_not_a_tell():
    world, _ = fresh()
    card = world.characters["innkeeper"].card
    assert "coins to keep your mouth shut" in card.secret
    assert "too frightened" not in card.secret


def test_wine_to_the_wolf_heals_it_and_ends_the_night():
    world, state = fresh()
    place(state, "player", (9, 3))
    rnd = make_round(world, state)
    commands.run(rnd, "player", "give", {"item": "blackberry_wine", "target": "woodcutter"})
    assert state.ending == "frenzy"
    assert "wound closes" in world.endings["frenzy"].epilogue


# ---------------------------------------------------------------- D32: words go to someone; never a default shout


def test_words_go_to_the_person_the_npc_walked_up_to():
    # Before: the woodcutter walked up to her, named no one, and his plea was shouted to the whole room.
    world, state = fresh()
    rnd = make_round(world, state, rolls=[10] * 6)
    apply_npc_turn(rnd, "woodcutter", NpcReply(move="player", words=PLEA, persuade=True), None)
    line = next(line for line in rnd.lines if line["speaker"] == "woodcutter")
    assert line["to"] == ["player"] and not line["shout"]
    assert not any(r["kind"] == "persuasion" and r["listener"] == "hunter" for r in rnd.records)


def test_no_audience_is_none_not_a_shout():
    world, state = fresh()
    rnd = make_round(world, state)
    assert default_audience(rnd, "woodcutter", None) is None
    assert default_audience(rnd, "woodcutter", None, "player") == ["player"]
    assert default_audience(rnd, "woodcutter", "innkeeper", "player") == ["innkeeper"]  # an answer first
    assert default_audience(rnd, "hunter", None, None, "woodcutter") == ["woodcutter"]
    assert default_audience(rnd, "woodcutter", None, "fireplace") is None


def test_reply_with_no_one_to_hear_it_is_sent_back_once():
    world, state = fresh()
    rnd = make_round(world, state)
    check = check_npc(rnd, "woodcutter")
    problem = check(NpcReply(words=PLEA))
    assert problem and "your words reach no one" in problem and "'player'" in problem
    # Live recording, round 3: the chef missed twice and lost his whole turn. Now a second miss keeps the turn;
    # the engine then drops only the words (no_audience).
    assert check(NpcReply(move="hall", words=PLEA)) is None
    assert check_npc(rnd, "woodcutter")(NpcReply(move="player", words=PLEA)) is None
    assert check_npc(rnd, "woodcutter", "player")(NpcReply(words=PLEA)) is None


def test_words_with_no_audience_that_still_arrive_go_unsaid():
    world, state = fresh()
    rnd = make_round(world, state)
    apply_npc_turn(rnd, "woodcutter", NpcReply(words=PLEA), None)
    assert not [line for line in rnd.lines if line["speaker"] == "woodcutter" and line["words"]]
    assert any(r["kind"] == "no_audience" for r in rnd.records)


def test_a_chosen_shout_is_still_a_shout():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[10] * 6)
    apply_npc_turn(rnd, "woodcutter", NpcReply(command="talk", params={"to": "everyone"}, words="Help!"), None)
    assert _shouts(rnd, "woodcutter")


def test_her_unaddressed_line_with_no_conversation_is_said_to_the_room():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[10] * 6)
    from gm.models.social_protocol import InterpreterReply
    from gm.social.engine import player_action

    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": [], "words": "Is anyone awake?"}]))
    assert _shouts(rnd, "player")


def test_round_one_replayed_no_shout_and_no_alarm_for_the_hunter():
    script = Script([act(move="innkeeper", lines=[{"to": ["innkeeper"], "words": ASK}])],
                    npcs={(1, "woodcutter"): {"move": "player", "words": PLEA, "persuade": True,
                                              "manner": "friendly"}})
    world = inn()
    loop = SocialLoop(world, new_social_state(world, "t"), script, dice=Dice(scripted=[10] * 20))
    event = loop.run_round("(scripted)").event
    plea = next(line for line in event.lines if line["speaker"] == "woodcutter")
    assert plea["to"] == ["player"] and not plea["shout"]
    assert not any(k.startswith("r1:npc:hunter") for k in script.keys)


# ---------------------------------------------------------------- D32: a gesture keeps secrets too


def test_gesture_that_gives_away_a_kept_fact_is_sent_back():
    world, state = fresh()
    place(state, "player", (11, 5))
    rnd = make_round(world, state)
    reply = NpcReply(words="A werewolf? Rooms cost coin.", gesture="glances at the woodcutter's left hand, "
                     "still dripping blood in his mind")
    problem = check_npc(rnd, "innkeeper", "player")(reply)
    assert problem and "gesture gives away" in problem
    assert check_npc(rnd, "innkeeper", "player")(NpcReply(words="Rooms cost coin.", gesture="wipes the mug")) is None


def test_leak_check_reads_gestures():
    from types import SimpleNamespace

    world, state = fresh()
    line = {"speaker": "innkeeper", "words": "", "facts": [], "gesture": "stares at the left hand, dripping blood"}
    event = SimpleNamespace(state_after=state, narration_source="fallback", narration="", lines=[line])
    assert any("gesture guarded f_left_hand_bleeds" in p for p in check_round(world, event))


# ---------------------------------------------------------------- D33: what backs an accusation


def test_a_bare_accusation_reads_as_bare():
    world, state = fresh()
    rnd = make_round(world, state)
    claim = add_claim(rnd, "hunter", "a_chef_is_werewolf", "player")
    row = claim_row(rnd, "hunter", claim)
    assert row["evidence given"] == "none: just the accusation" and "you already know" not in row


def test_an_accusation_shows_the_evidence_given_with_it_and_what_the_listener_knows():
    world, state = fresh()
    rnd = make_round(world, state)
    add_claim(rnd, "hunter", "f_left_hand_bleeds", "player")
    claim = add_claim(rnd, "hunter", "a_woodcutter_is_werewolf", "player")
    row = claim_row(rnd, "hunter", claim)
    assert row["evidence given"] == [world.facts["f_left_hand_bleeds"].text]
    believe(rnd, "hunter", "f_walks_without_limp", "inspect", strong=True)
    assert world.facts["f_walks_without_limp"].text in claim_row(rnd, "hunter", claim)["you already know"]


def test_evidence_from_another_speaker_or_round_is_not_hers():
    world, state = fresh()
    rnd = make_round(world, state)
    add_claim(rnd, "hunter", "f_left_hand_bleeds", "innkeeper")
    claim = add_claim(rnd, "hunter", "a_woodcutter_is_werewolf", "player")
    assert claim_row(rnd, "hunter", claim)["evidence given"] == "none: just the accusation"


def test_a_plain_fact_claim_has_no_evidence_field():
    world, state = fresh()
    rnd = make_round(world, state)
    claim = add_claim(rnd, "hunter", "l_sprained_ankle", "woodcutter")
    assert "evidence given" not in claim_row(rnd, "hunter", claim)


def test_briefing_shows_the_evidence():
    world, state = fresh()
    rnd = make_round(world, state)
    add_claim(rnd, "hunter", "a_chef_is_werewolf", "player")
    assert "none: just the accusation" in npc_user(rnd, "hunter", "addressed", "test")


# ---------------------------------------------------------------- D34: gestures print with their lines


def _line(speaker, words, gesture=None, to=("player",)):
    return {"speaker": speaker, "to": list(to), "listeners": list(to), "words": words, "facts": [],
            "manner": "calm", "shout": False, "gesture": gesture, "conversation": "t1"}


def test_gesture_prints_beside_its_line():
    world, state = fresh()
    rnd = make_round(world, state)
    out = dialogue_lines(rnd, [_line("innkeeper", "Rooms cost coin.", "Wipes the same mug slowly.")], "player")
    assert out == [("The innkeeper (to you):", '"Rooms cost coin." [wipes the same mug slowly]')]


def test_a_gesture_alone_is_its_own_line_and_her_own_is_not_shown():
    world, state = fresh()
    rnd = make_round(world, state)
    out = dialogue_lines(rnd, [_line("hunter", "", "Shifts the rifle across his knees."),
                               _line("player", "Hello.", "waves", to=("innkeeper",))], "player")
    assert out == [("The hunter", "shifts the rifle across his knees."), ("You (to the innkeeper):", '"Hello."')]


def test_narrator_never_sees_gestures():
    world, state = fresh()
    rnd = make_round(world, state)
    text = narrator_user(rnd, "x", None, [_line("innkeeper", "Rooms cost coin.", "eyes dart to the woodcutter")],
                         None)
    assert "eyes dart" not in text and "Rooms cost coin." in text


# ---------------------------------------------------------------- prompt rules


def test_npc_prompt_holds_the_reaction_rules():
    world, state = fresh()
    system = npc_system(make_round(world, state), "hunter")
    assert "Make a judgment only when one clearly applies" in system
    assert "words AND your gesture" in system
    assert "third person, starting with a verb" in system
    assert '"everyone" is a shout' in system


# ---------------------------------------------------------------- D35: the reaction judge


VERDICT = {"follows": "yes", "leak": "hint", "outside_knowledge": "none", "story": "suspense",
           "why": "His glance points at the woodcutter.", "quote": "eyes darting toward the woodcutter"}


def test_flags_name_the_faults_only():
    assert flags(ReactionVerdict(**VERDICT)) == ["leak (hint)"]
    clean = ReactionVerdict(**{**VERDICT, "leak": "none", "story": "stalls"})
    assert flags(clean) == []
    bad = ReactionVerdict(**{**VERDICT, "follows": "no", "leak": "none", "outside_knowledge": "some"})
    assert flags(bad) == ["does not follow", "outside knowledge"]


def test_judge_reads_the_briefing_and_the_action():
    text = judge_user([{"role": "system", "content": "CARD"}, {"role": "user", "content": "SITUATION"}],
                      '{"words": "hi"}', "talk done")
    assert "CARD" in text and "SITUATION" in text and '{"words": "hi"}' in text and "talk done" in text


def test_judge_turn_returns_a_verdict_or_none():
    briefing = [{"role": "system", "content": "c"}, {"role": "user", "content": "u"}]
    verdict, _ = judge_turn(RecordedClient({"k": json.dumps(VERDICT)}), key="k", actor="innkeeper",
                            briefing=briefing, action="{}")
    assert verdict.leak == "hint"
    failed, record = judge_turn(RecordedClient({"k": "nonsense", "k#2": "still nonsense"}), key="k",
                                actor="innkeeper", briefing=briefing, action="{}")
    assert failed is None and record.outcome == "default"


def test_review_rebuilds_each_npc_prompt_from_the_log():
    script = Script([act(move="innkeeper", lines=[{"to": ["innkeeper"], "words": ASK}])],
                    npcs={(1, "innkeeper"): {"words": "Rooms cost coin.", "gesture": "wipes the mug"}})
    world = inn()
    loop = SocialLoop(world, new_social_state(world, "t"), script, dice=Dice(scripted=[10] * 20))
    event = loop.run_round("(scripted)").event
    turns = npc_turns(world, event)
    keeper = next(t for t in turns if t.npc == "innkeeper")
    assert keeper.identical and "You play the innkeeper" in keeper.briefing[0]["content"]
    assert "Rooms cost coin." in keeper.reply and "talk done" in keeper.note
    keeper.verdict, keeper.flags = ReactionVerdict(**VERDICT), ["leak (hint)"]
    assert "Round 1: innkeeper (addressed) - FLAG leak (hint)" in report(turns)


def test_engine_note_says_what_happened_to_the_reply():
    records = [{"kind": "verdict", "actor": "hunter", "command": "talk", "ok": True, "message": "",
                "effects": {"listeners": ["player"]}}, {"kind": "no_audience", "npc": "hunter"}]
    assert engine_note(records, "hunter") == "talk done, heard by ['player']; no_audience"


def test_review_refuses_a_round_from_another_world_version():
    import pytest

    from gm.social.review import CannotReview

    script = Script([act(command="wait")])
    world = inn()
    loop = SocialLoop(world, new_social_state(world, "t"), script, dice=Dice(scripted=[10] * 20))
    event = loop.run_round("(scripted)").event
    event.state_before.world_version = 1
    with pytest.raises(CannotReview):
        npc_turns(world, event)


def test_words_said_with_a_deed_go_to_its_target_when_no_one_asked():
    # The judgment eval: the hunter fired at the tied wolf saying "It's done running." and was sent back twice.
    world, state = fresh()
    rnd = make_round(world, state)
    reply = NpcReply(command="detain", params={"target": "woodcutter"}, words="Not another step.")
    assert check_npc(rnd, "hunter")(reply) is None


def test_a_claim_from_someone_trusted_says_so():
    world, state = fresh()
    state.characters["hunter"].scores["player"] = 10
    rnd = make_round(world, state)
    add_claim(rnd, "hunter", "f_wine_heals", "player")
    assert "You trust the one who said it." in npc_user(rnd, "hunter", "addressed", "test")


def test_wolf_card_hides_the_arm():
    world, _ = fresh()
    assert "Keep your wounded left arm hidden" in world.characters["woodcutter"].card.secret


def test_bribe_leak_words_catch_the_bribe_not_talk_of_quiet_and_coin():
    # Judgment eval: "quiet means no repairs coming out of my coin" was refused as the bribe.
    from gm.social.leaks import mentions

    world, _ = fresh()
    assert not mentions(world, "f_innkeeper_paid_off", "Quiet means no repairs coming out of my coin.")
    assert mentions(world, "f_innkeeper_paid_off", "He slipped me coin to look the other way.")
    assert mentions(world, "f_innkeeper_paid_off", "He paid me to keep quiet.")

