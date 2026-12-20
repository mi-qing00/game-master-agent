"""The engine's output to a front end is plain data (D63): JSON-ready, free of terminal codes, and enough for the
terminal to print the round with nothing else."""

from gm.core.dice import Dice
from gm.engine.session.loop import SocialLoop
from gm.engine.session.output import Line, Prose, RoundView
from gm.frontends.cli.main import print_round
from tests.rules_world import fresh_rules
from tests.social_support import Script, act

WORDS = "That costs a copper."
ESC = "\x1b["


def _talk_round() -> RoundView:
    loop = SocialLoop(*fresh_rules(), Script([act("talk", params={"to": ["keeper"], "words": "May I look?"})],
                                             {(1, "keeper"): {"command": "talk", "params": {"to": ["player"]},
                                                              "words": WORDS}}), dice=Dice(scripted=[10] * 20))
    return loop.run_round("(scripted)").view


def test_a_round_view_is_json_with_no_terminal_codes():
    view = _talk_round()
    text = view.model_dump_json()
    assert ESC not in text
    assert RoundView.model_validate_json(text) == view


def test_the_view_keeps_prose_and_lines_in_the_order_they_happened():
    view = _talk_round()
    assert view.kind == "story" and view.round == 1
    assert isinstance(view.passage[0], Prose) and view.passage[0].text == "The fire crackles."
    lines = [p for p in view.passage if isinstance(p, Line)]
    assert [(line.speaker, line.words) for line in lines] == [
        ("You (to the keeper):", '"May I look?"'), ("The keeper (to you):", f'"{WORDS}"')]


def test_a_question_back_to_the_player_is_the_game_master_not_story():
    loop = SocialLoop(*fresh_rules(), Script([{"kind": "clarify", "question": "Which door?"}]),
                      dice=Dice(scripted=[10] * 20))
    view = loop.run_round("open it").view
    assert view.kind == "clarify" and view.passage == [Prose(text="Which door?")]


def test_the_terminal_prints_a_round_from_its_view_alone(capsys, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    world, _ = fresh_rules()
    print_round(world, _talk_round(), "story")
    out = capsys.readouterr().out
    assert out.index("The fire crackles.") < out.index("May I look?") < out.index(WORDS)
