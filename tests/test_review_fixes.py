"""The eng review of 48f0f1f (T1-T8) and the design review (D1-D7) of the player-facing text.

Each test names what a player would have seen go wrong before the fix.
"""

import json

import pytest

from gm.core import terminal as term
from gm.core.dice import Dice
from gm.core.storage import SessionFiles, WorldMismatchError
from gm.models.social_protocol import InterpreterReply, NpcReply
from gm.social import commands
from gm.social.engine import apply_npc_turn, player_action
from gm.social.grid import area_of, people_in
from gm.social.loop import CLARIFY_DEFAULT, SocialLoop
from gm.social.prompts.interpreter import check_interpreter
from gm.social.prompts.npc import check_npc
from gm.social.round import persuasion_roll
from gm.social.screens import how_to_play, resume_recap, round_title, scene_text
from gm.social.storage import open_social
from tests.social_support import Script, act, fresh, make_round

THREAT = "Open those stairs or you will regret it."


def _verdicts(rnd, actor="player"):
    return [r for r in rnd.records if r["kind"] == "verdict" and r["actor"] == actor]


def _rolls(rnd):
    return [r for r in rnd.records if r["kind"] == "persuasion" and not r.get("already_rolled")]


# ---------------------------------------------------------------- T1: one roll per speaker and listener


def test_four_lines_to_one_listener_roll_once():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[2, 3, 4, 19])
    lines = [{"to": ["innkeeper"], "words": f"Please, sir, {n}.", "persuade": True} for n in range(4)]
    player_action(rnd, InterpreterReply(kind="act", lines=lines))
    assert len(_rolls(rnd)) == 1
    assert rnd.rolls == [2]
    assert "innkeeper" not in rnd.persuaded  # the 19 was never rolled
    assert sum(1 for r in rnd.records if r.get("already_rolled")) == 3


def test_a_second_listener_still_gets_its_own_roll():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[5, 18])
    assert persuasion_roll(rnd, "player", "innkeeper") is False
    assert persuasion_roll(rnd, "player", "hunter") is True
    assert persuasion_roll(rnd, "player", "innkeeper") is False  # reused, no new die
    assert rnd.rolls == [5, 18]


def test_npcs_get_one_roll_per_listener_too():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[19, 1])
    assert persuasion_roll(rnd, "hunter", "innkeeper") is True
    assert persuasion_roll(rnd, "hunter", "innkeeper") is True
    assert rnd.rolls == [19]


def test_a_landed_roll_reused_for_a_named_line_opens_guarded_facts():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[20])
    persuasion_roll(rnd, "player", "innkeeper", asked=False)  # a shout landed first
    assert "player" not in rnd.persuaded_by.get("innkeeper", set())
    persuasion_roll(rnd, "player", "innkeeper", asked=True)
    assert "player" in rnd.persuaded_by["innkeeper"]


# ---------------------------------------------------------------- T2 (D30): a tone on each line


def test_a_threat_beside_a_harmless_deed_stays_a_threat():
    world, state = fresh()
    rnd = make_round(world, state)
    reading = InterpreterReply(kind="act", command="inspect", params={"target": "counter"}, manner="calm",
                               lines=[{"to": ["innkeeper"], "words": THREAT, "manner": "threatening"}])
    player_action(rnd, reading)
    manners = {r["command"]: r["manner"] for r in _verdicts(rnd)}
    assert manners == {"talk": "threatening", "inspect": "calm"}
    assert any(c.npc == "innkeeper" and c.detector == "manner" for c in rnd.state.score_log)


def test_mixed_lines_keep_their_own_tones():
    world, state = fresh()
    rnd = make_round(world, state)
    reading = InterpreterReply(kind="act", lines=[
        {"to": ["innkeeper"], "words": "Thank you for the fire.", "manner": "friendly"},
        {"to": ["woodcutter"], "words": "Touch my basket and I scream.", "manner": "threatening"}])
    player_action(rnd, reading)
    assert [r["manner"] for r in _verdicts(rnd)] == ["friendly", "threatening"]


def test_a_line_without_a_tone_takes_the_message_tone_only_without_a_deed():
    world, state = fresh()
    rnd = make_round(world, state)
    player_action(rnd, InterpreterReply(kind="act", manner="threatening",
                                        lines=[{"to": ["innkeeper"], "words": THREAT}]))
    assert _verdicts(rnd)[-1]["manner"] == "threatening"


def test_several_threats_in_one_message_count_once_per_witness():
    world, state = fresh()
    rnd = make_round(world, state)
    lines = [{"to": ["innkeeper"], "words": f"{THREAT} {n}", "manner": "threatening"} for n in range(3)]
    player_action(rnd, InterpreterReply(kind="act", lines=lines))
    counted = [(c.npc, c.category) for c in rnd.state.score_log if c.detector == "manner" and c.toward == "player"]
    assert counted and len(counted) == len(set(counted))
    assert any(r["kind"] == "manner_repeat" for r in rnd.records)


# ---------------------------------------------------------------- T3: walking with command "move"


def test_player_command_move_walks_before_speaking():
    world, state = fresh()
    rnd = make_round(world, state)
    reading = InterpreterReply(kind="act", command="move", params={"to": "chef"},
                               lines=[{"to": ["chef"], "words": "Is there any bread left?"}])
    player_action(rnd, reading)
    assert [r["command"] for r in _verdicts(rnd)] == ["move", "talk"]
    assert area_of(world, rnd.state, "player") == area_of(world, rnd.state, "chef")
    assert any(r["kind"] == "move_merged" for r in rnd.records)
    talk = _verdicts(rnd)[-1]
    assert talk["ok"]


def test_a_second_destination_is_dropped_and_logged():
    world, state = fresh()
    rnd = make_round(world, state)
    player_action(rnd, InterpreterReply(kind="act", move="hunter", command="move", params={"to": "chef"}))
    assert [r["params"]["to"] for r in _verdicts(rnd)] == ["hunter"]
    assert any(r["kind"] == "dropped" and "chef" in r["what"] for r in rnd.records)


def test_npc_command_move_with_words_moves_then_speaks():
    world, state = fresh()
    rnd = make_round(world, state)
    reply = NpcReply(command="move", params={"to": "kitchen"}, words="I'll fetch the silver.")
    apply_npc_turn(rnd, "innkeeper", reply, "player")
    assert [r["command"] for r in _verdicts(rnd, "innkeeper")] == ["move", "talk"]
    assert area_of(world, rnd.state, "innkeeper") == "kitchen"


# ---------------------------------------------------------------- T4: who a line is addressed to


def test_naming_only_herself_addresses_nobody():
    # Before T4 this fell back to "the whole conversation" and everyone in it rolled persuasion.
    world, state = fresh()
    rnd = make_round(world, state, rolls=[20, 20])
    commands.run(rnd, "player", "talk", {"to": ["innkeeper", "hunter"], "words": "Good evening."})
    rnd.records.clear()
    rnd.queue.clear()
    commands.run(rnd, "player", "talk", {"to": ["player"], "words": "Please help me!"}, persuade=True)
    assert not _rolls(rnd)
    assert not rnd.queue
    assert any(r["kind"] == "addressed_absent" for r in rnd.records)


def test_naming_someone_in_another_room_is_refused():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[20])
    commands.run(rnd, "player", "talk", {"to": ["chef"], "words": "Please help!"}, persuade=True)
    assert not _verdicts(rnd)[-1]["ok"] and not _rolls(rnd)


def test_an_empty_to_goes_to_her_conversation():
    world, state = fresh()
    rnd = make_round(world, state, rolls=[20, 20])
    commands.run(rnd, "player", "talk", {"to": ["innkeeper"], "words": "Good evening."})
    rnd.records.clear()
    rnd.queue.clear()
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": [], "words": "Can you help?", "persuade": True}]))
    assert [r["listener"] for r in _rolls(rnd)] == ["innkeeper"]


def test_checks_refuse_the_speakers_own_id():
    world, state = fresh()
    rnd = make_round(world, state)
    bad = InterpreterReply(kind="act", lines=[{"to": ["player"], "words": "Hello me."}])
    assert "herself" in check_interpreter(rnd)(bad)
    npc_bad = NpcReply(command="talk", params={"to": ["hunter"]}, words="Hm.")
    assert "yourself" in check_npc(rnd, "hunter")(npc_bad)


# ---------------------------------------------------------------- T6: one "who is here" helper


def test_people_in_lists_the_living_in_an_area():
    world, state = fresh()
    hall = area_of(world, state, "player")
    everyone = people_in(world, state, hall)
    assert "player" in everyone and "chef" not in everyone
    assert "player" not in people_in(world, state, hall, exclude="player")
    state.characters["hunter"].alive = False
    assert "hunter" not in people_in(world, state, hall)
    assert people_in(world, state, None) == []


# ---------------------------------------------------------------- T8: screens and saves


def test_scene_with_nobody_in_sight_has_no_people_list():
    world, state = fresh()
    for npc in ("hunter", "innkeeper", "woodcutter"):
        state.characters[npc].alive = False
    text = scene_text(world, state, "player")
    assert "In sight:" not in text
    assert "the hunter" not in text.lower().split("through the doorway")[0]


def test_a_dead_npc_is_not_in_sight():
    world, state = fresh()
    state.characters["hunter"].alive = False
    assert "The hunter," not in scene_text(world, state, "player")


def test_open_social_new_resume_and_mismatch(tmp_path):
    world, _ = fresh()
    files = SessionFiles("t", saves_dir=tmp_path)
    state, resumed = open_social(files, world)
    assert not resumed and files.state_path.exists()
    state.round = 3
    files.state_path.write_text(state.model_dump_json())
    again, resumed = open_social(files, world)
    assert resumed and again.round == 3
    data = json.loads(files.state_path.read_text())
    data["world_version"] = -1
    files.state_path.write_text(json.dumps(data))
    with pytest.raises(WorldMismatchError):
        open_social(files, world)


# ---------------------------------------------------------------- design review: terminal and screens


@pytest.mark.parametrize("text,expected", [
    ("/look", (True, "look")), ("/LOOK", (True, "look")), ("/state now", (True, "state")),
    ("/stat", (True, None)), ("/", (True, None)), ("look around", (False, None)), ("hello /look", (False, None)),
])
def test_any_slash_line_is_a_command_never_a_round(text, expected):
    assert term.slash_command(text) == expected


def test_no_color_turns_color_off(monkeypatch):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    monkeypatch.setenv("NO_COLOR", "1")
    assert term.paint("x", "gm") == "x"
    monkeypatch.delenv("NO_COLOR")
    assert term.paint("x", "gm") == "\033[33mx\033[0m"


def test_story_wraps_at_word_boundaries(monkeypatch):
    monkeypatch.setenv("COLUMNS", "40")
    text = term.story("The innkeeper's rough fingers close around the purse, and he bends near you.")
    assert all(len(line) <= 40 for line in text.split("\n"))
    assert "fingers close" in text.replace("\n", " ")
    monkeypatch.setenv("COLUMNS", "300")
    assert all(len(line) <= term.MAX_WIDTH for line in term.story("word " * 100).split("\n"))


def test_gm_and_notice_carry_text_markers_without_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert term.gm("Who?").startswith("(Game master) Who?")
    assert term.notice("It lands.").startswith("  » It lands.")
    assert term.header("Round 1") == "── Round 1 ──"


def test_round_title_carries_the_moon():
    world, _ = fresh()
    assert round_title(world, 1) == f"Round 1 of {world.rules.max_turns} · {world.clock[0]}"
    assert round_title(world, 99) == f"Round 99 of {world.rules.max_turns}"


def test_resume_recap_shows_last_round_and_objective():
    world, state = fresh()
    state.round = 4
    text = resume_recap(world, state, 'The fire crackles.\n\nThe hunter (to you): "Hm."')
    assert "Resumed after round 4" in text and world.clock[3] in text
    assert "Last time:" in text and "The hunter (to you)" in text
    assert "Objective:" in text


def test_help_names_every_command_and_the_round_count():
    world, _ = fresh()
    text = how_to_play(world)
    assert all(f"/{c}" in text for c in term.COMMANDS)
    assert str(world.rules.max_turns) in text


def test_a_failed_interpreter_call_is_honest_and_passes_no_time():
    world, state = fresh()

    class Broken:
        def reply(self, *args, **kwargs):
            raise RuntimeError("down")

    loop = SocialLoop(world, state, Broken(), dice=Dice(scripted=[10] * 5), timeout_s=1)
    outcome = loop.run_round("hello")
    assert outcome.source == "clarify"
    assert outcome.narration == CLARIFY_DEFAULT.question
    assert "nothing happened" in outcome.narration
    assert not outcome.time_passed and loop.state.round == 0


def test_outcome_gives_prose_and_dialogue_apart():
    world, state = fresh()
    words = "The stairs cost a copper."
    loop = SocialLoop(world, state, Script([act(None, lines=[{"to": ["innkeeper"], "words": "Hello."}])],
                                           {(1, "innkeeper"): {"command": "talk", "params": {"to": ["player"]},
                                                               "words": words}}),
                      dice=Dice(scripted=[10] * 10))
    outcome = loop.run_round("x")
    assert ("You (to the innkeeper):", '"Hello."') in outcome.spoken
    assert ("The innkeeper (to you):", f'"{words}"') in outcome.spoken
    assert words not in outcome.prose


def test_bullet_lines_wrap_under_their_text(monkeypatch):
    monkeypatch.setenv("COLUMNS", "30")
    lines = term.story("- The hunter, across the hall. A broad, grizzled man.").split("\n")
    assert lines[0].startswith("- ") and all(line.startswith("  ") for line in lines[1:])
