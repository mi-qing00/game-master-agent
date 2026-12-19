"""What people think, on the small world built in code: scores and labels, detectors, claims, beliefs and
evidence, suspicion and proof, guarded facts, persuasion rolls and moods.
"""

from types import SimpleNamespace

import pytest

from gm.engine.models.protocol import InterpreterReply
from gm.engine.models.world import Manner, SocialWorld
from gm.engine.prompts.npc import npc_user
from gm.engine.prompts.views import kept_facts
from gm.engine.rules import commands
from gm.engine.rules.leaks import check_round, mentions
from gm.engine.rules.primitives import Ctx
from gm.engine.rules.round import (
    add_claim,
    believe,
    believes,
    change_score,
    doubt,
    judge_claim,
    label,
    persuasion_roll,
)
from gm.engine.rules.speech import WITHHELD, guarded, speak
from gm.engine.rules.steps import (
    end_round,
    invariants,
    player_action,
)
from tests.rules_world import (
    BY_COOK,
    BY_GUARD,
    BY_KEEPER,
    fresh_rules,
    guard_with_keeper,
    rule_named,
    rules_round,
    rules_world_data,
)
from tests.social_support import make_round, persuasion_rolls, place, seen


def _guard_says(words, facts=(), trusted=False, volume="talk"):
    world, state = guard_with_keeper()
    if trusted:
        state.characters["guard"].scores["player"] = 25
    rnd = make_round(world, state, rolls=[10] * 6)
    speak(Ctx(rnd=rnd, actor="guard", params={"to": ["player"], "words": words, "volume": volume},
              facts=list(facts), persuade=True))
    return rnd


def test_a_conclusion_from_clues_is_suspicion_until_proof():
    from gm.engine.rules.round import believe

    data = rules_world_data()
    rule_named(data, "clue_chain")["then"][0]["strong"] = False
    world = SocialWorld.model_validate(data)
    state = fresh_rules()[1]
    rnd = make_round(world, state)
    believe(rnd, "guard", "f_bloody_hand", "player")
    wolf = state.characters["guard"].beliefs["a_wolf"]
    assert wolf.stance == "believed" and not wolf.strong  # his own shot is first-hand, but it is still a hunch
    believe(rnd, "guard", "f_flinch", "seen")
    assert state.characters["guard"].beliefs["a_wolf"].strong  # what he saw makes him sure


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


def test_one_werewolf_the_newer_belief_replaces_the_older():
    world, state, rnd = rules_round()
    for fact in ("a_cook", "a_keeper"):
        judge_claim(rnd, "guard", add_claim(rnd, "guard", fact, "wolf").id, "believe")
    assert believes(state, "guard", "a_keeper") and not believes(state, "guard", "a_cook")
    assert invariants(world, state) == []


def test_one_werewolf_own_evidence_is_not_replaced_by_hearsay():
    world, state, rnd = rules_round()
    believe(rnd, "guard", "a_cook", "seen")
    judge_claim(rnd, "guard", add_claim(rnd, "guard", "a_keeper", "wolf").id, "believe")
    assert believes(state, "guard", "a_cook") and not believes(state, "guard", "a_keeper")
    assert any(r["kind"] == "one_werewolf" and r["why"] == "own evidence over hearsay" for r in rnd.records)
    assert invariants(world, state) == []


def test_a_claim_that_would_replace_an_accusation_says_so():
    from gm.engine.prompts.judgment import JudgmentView

    _, state, rnd = rules_round()
    judge_claim(rnd, "guard", add_claim(rnd, "guard", "a_cook", "wolf").id, "believe")
    add_claim(rnd, "guard", "a_keeper", "player")
    row = JudgmentView(rnd, "guard").claims()[0]
    assert row["conflicts with"] == [{"you believe": "The cook is the werewolf.",
                                      "because": f"the wolf said it (you are {label(rnd.world, state, 'guard', 'wolf')} "
                                                 "toward them)"}]


def test_no_claim_about_the_listener_itself():
    _, state, rnd = rules_round()
    assert add_claim(rnd, "cook", "a_cook", "player") is None
    assert state.characters["cook"].claims == []
    assert any(r["kind"] == "claim_skipped" and r["reason"] == "about themselves" for r in rnd.records)


def test_no_claim_about_what_the_listener_knows_first_hand():
    _, state, rnd = rules_round()
    assert add_claim(rnd, "guard", "f_shot_arm", "player") is None
    assert state.characters["guard"].claims == []
    assert state.characters["guard"].beliefs["f_shot_arm"].source == "self"
    assert any(r["kind"] == "belief_known" and r["who"] == "guard" for r in rnd.records)


def test_the_player_hearing_what_she_knows_writes_no_note():
    _, state, rnd = rules_round()
    notes = len(state.journal)
    add_claim(rnd, "player", "f_medicine_heals", "guard")
    belief = state.characters["player"].beliefs["f_medicine_heals"]
    assert len(state.journal) == notes and belief.source == "self" and belief.speakers == []


def test_a_second_speaker_doubted_adds_no_support():
    world, state, rnd = rules_round()
    judge_claim(rnd, "cook", add_claim(rnd, "cook", "a_wolf", "player").id, "believe")
    judge_claim(rnd, "cook", add_claim(rnd, "cook", "a_wolf", "keeper").id, "doubt")
    assert believes(state, "cook", "a_wolf")
    assert state.characters["cook"].beliefs["a_wolf"].speakers == ["player"]
    assert label(world, state, "cook", "wolf") != "hostile"
    assert any(r["kind"] == "support_refused" for r in rnd.records)


def test_the_same_speaker_again_is_nothing_new():
    _, state, rnd = rules_round()
    judge_claim(rnd, "cook", add_claim(rnd, "cook", "a_wolf", "player").id, "believe")
    score = state.characters["cook"].scores["wolf"]
    judge_claim(rnd, "cook", add_claim(rnd, "cook", "a_wolf", "player").id, "believe")
    assert state.characters["cook"].scores["wolf"] == score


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
    from gm.engine.prompts.views import guarded_view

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
    assert len(persuasion_rolls(rnd)) == 1 and rnd.rolls == [2]
    assert "keeper" not in rnd.persuaded
    assert sum(1 for r in rnd.records if r.get("already_rolled")) == 3


def test_a_landed_roll_reused_for_a_named_line_opens_guarded_facts():
    _, _, rnd = rules_round(rolls=[20])
    persuasion_roll(rnd, "player", "keeper", asked=False)  # a shout landed first
    assert "player" not in rnd.persuaded_by.get("keeper", set())
    persuasion_roll(rnd, "player", "keeper", asked=True)
    assert "player" in rnd.persuaded_by["keeper"]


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


def test_no_one_comes_to_believe_an_accusation_about_themselves():
    world, state = fresh_rules()
    rnd = make_round(world, state, number=1)
    believe(rnd, "wolf", "f_bloody_hand", "keeper")
    believe(rnd, "wolf", "f_shot_arm", "guard")  # the clue chain concludes a_wolf for anyone else
    assert not believes(state, "wolf", "a_wolf")
    assert any(r["kind"] == "belief_skipped" for r in rnd.records)
