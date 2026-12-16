"""What the player sees: the terminal, the scene and /state screens, dialogue lines, resume. Saves.

World-specific screens run on the small world built in code (tests/rules_world.py).
"""

import json

import pytest

from gm.core import terminal as term
from gm.core.dice import Dice
from gm.core.storage import SessionFiles, WorldMismatchError
from gm.models.social import Status
from gm.social.conversations import WITHHELD
from gm.social.loop import SocialLoop
from gm.social.prompts.narrator import dialogue, dialogue_lines
from gm.social.round import believe
from gm.social.screens import current_objective, how_to_play, player_card, resume_recap, round_title, scene_text
from gm.social.storage import open_social
from tests.rules_world import fresh_rules, rules_round
from tests.social_support import Script, act

# ====================================================================== terminal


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
    text = term.story("The keeper's rough fingers close around the purse, and he bends near you.")
    assert all(len(line) <= 40 for line in text.split("\n"))
    assert "fingers close" in text.replace("\n", " ")
    monkeypatch.setenv("COLUMNS", "300")
    assert all(len(line) <= term.MAX_WIDTH for line in term.story("word " * 100).split("\n"))


def test_bullet_lines_wrap_under_their_text(monkeypatch):
    monkeypatch.setenv("COLUMNS", "30")
    lines = term.story("- The guard, across the room. A broad, grizzled man.").split("\n")
    assert lines[0].startswith("- ") and all(line.startswith("  ") for line in lines[1:])


def test_gm_and_notice_carry_text_markers_without_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert term.gm("Who?").startswith("(Game master) Who?")
    assert term.notice("It lands.").startswith("  » It lands.")
    assert term.header("Round 1") == "── Round 1 ──"


# ====================================================================== scene, /state and objective


def test_scene_names_the_people_in_sight_and_the_room_beyond():
    world, state = fresh_rules()
    text = scene_text(world, state, "player")
    assert "- The guard," in text and "- The wolf," in text
    assert "Through the doorway, in the back: the cook." in text
    assert "werewolf" not in text.lower()


def test_scene_follows_state():
    world, state = fresh_rules()
    state.characters["keeper"].pos = (6, 3)
    state.characters["wolf"].statuses.append(Status(name="detained", since=1, until=2))
    assert "- The keeper, right beside you." in scene_text(world, state, "player")
    for npc in ("guard", "keeper", "wolf"):
        state.characters[npc].alive = False
    text = scene_text(world, state, "player")
    assert "In sight:" not in text and "The guard," not in text


def test_objective_follows_what_she_knows():
    world, state, rnd = rules_round()
    assert current_objective(world, state) == "Find the wolf."
    believe(rnd, "player", "f_bloody_hand", "keeper")
    assert "hand was bloody" in current_objective(world, state)
    believe(rnd, "player", "a_wolf", "guard")  # hearsay: not sure yet
    assert "hand was bloody" in current_objective(world, state)
    believe(rnd, "player", "f_shot_arm", "guard", strong=True)  # completes her own clue chain
    assert current_objective(world, state).startswith("You are sure")


def test_state_card_shows_carry_stats_objective_and_attitudes():
    world, state = fresh_rules()
    card = player_card(world, state, 1)
    assert "Charisma +1" in card and f"Round 1 of {world.rules.max_turns}" in card
    assert "  - medicine: A small bottle." in card
    assert "Objective: Find the wolf." in card
    assert "  - the guard: suspicious" in card


def test_round_title_carries_the_clock():
    world, _ = fresh_rules()
    assert round_title(world, 1) == f"Round 1 of {world.rules.max_turns} · {world.clock[0]}"
    assert round_title(world, 99) == f"Round 99 of {world.rules.max_turns}"


def test_resume_recap_shows_last_round_and_objective():
    world, state = fresh_rules()
    state.round = 4
    text = resume_recap(world, state, 'The fire crackles.\n\nThe guard (to you): "Hm."')
    assert "Resumed after round 4" in text and world.clock[3] in text
    assert "Last time:" in text and "The guard (to you)" in text and "Objective:" in text


def test_help_names_every_command_and_the_round_count():
    world, _ = fresh_rules()
    text = how_to_play(world)
    assert all(f"/{c}" in text for c in term.COMMANDS) and str(world.rules.max_turns) in text


# ====================================================================== dialogue lines


def _line(speaker, words, gesture=None, to=("player",)):
    return {"speaker": speaker, "to": list(to), "listeners": list(to), "words": words, "facts": [],
            "manner": "calm", "shout": False, "gesture": gesture, "conversation": "t1"}


def test_dialogue_is_printed_verbatim_after_the_narration_with_her_own_line_first():
    words = "That costs a copper."
    loop = SocialLoop(*fresh_rules(), Script([act("talk", params={"to": ["keeper"], "words": "May I look?"})],
                                             {(1, "keeper"): {"command": "talk", "params": {"to": ["player"]},
                                                              "words": words}}), dice=Dice(scripted=[10] * 20))
    outcome = loop.run_round("(scripted)")
    assert outcome.narration.startswith("The fire crackles.")
    assert f'You (to the keeper): "May I look?"\nThe keeper (to you): "{words}"' in outcome.narration
    assert ("The keeper (to you):", f'"{words}"') in outcome.spoken and words not in outcome.prose


def test_withheld_line_reads_as_a_hesitation():
    _, _, rnd = rules_round()
    line = _line("guard", WITHHELD)
    assert dialogue(rnd, [line], "player") == "The guard starts to say something, then thinks better of it."


def test_gesture_prints_beside_its_line():
    _, _, rnd = rules_round()
    out = dialogue_lines(rnd, [_line("keeper", "Rooms cost coin.", "Wipes the same mug slowly.")], "player")
    assert out == [("The keeper (to you):", '"Rooms cost coin." [wipes the same mug slowly]')]


def test_a_gesture_alone_is_its_own_line_and_her_own_is_not_shown():
    _, _, rnd = rules_round()
    out = dialogue_lines(rnd, [_line("guard", "", "Shifts the rifle across his knees."),
                               _line("player", "Hello.", "waves", to=("keeper",))], "player")
    assert out == [("The guard", "shifts the rifle across his knees."), ("You (to the keeper):", '"Hello."')]


# ====================================================================== saves


def test_open_social_new_resume_and_mismatch(tmp_path):
    world, _ = fresh_rules()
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
