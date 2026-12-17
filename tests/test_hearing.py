"""Hearing by distance and volume (D45), on the small world built in code (tests/rules_world.py).

Front room: the hero (5, 3), the wolf (6, 1), the keeper (8, 4), the guard (9, 1, watchful). The cook is in
the back room. Talk carries 3 tiles, a whisper reaches only its listener next to the speaker, a shout the room.
"""

import pytest

from gm.models.social import Earshot, Volume
from gm.models.social_protocol import InterpreterReply, NpcReply
from gm.social import commands
from gm.social.engine import default_audience, heard_after_walk
from gm.social.hearing import audience, steps, talking_with, volume_of
from gm.social.prompts.interpreter import check_interpreter
from gm.social.prompts.npc import check_npc
from gm.social.prompts.views import in_earshot, voice_docs
from tests.rules_world import BY_COOK, BY_GUARD, BY_KEEPER, rules_round, rules_world
from tests.social_support import place, seen

# ====================================================================== the rule


def test_volume_defaults_to_talk_and_to_a_shout_for_everyone():
    assert volume_of(None, ["wolf"]) == Volume.TALK
    assert volume_of(None, "everyone") == Volume.SHOUT
    assert volume_of("whisper", "everyone") == Volume.WHISPER  # a chosen volume is kept


def test_steps_count_diagonals_as_one():
    assert steps((5, 3), (8, 4)) == 3 and steps((5, 3), (9, 1)) == 4


def test_a_shout_fills_the_room_and_is_heard_as_a_shout_next_door():
    world, state, _ = rules_round()
    heard = audience(world, state, "player", Volume.SHOUT, [], everyone=True)
    assert set(heard.hearers) == {"player", "wolf", "keeper", "guard"}
    assert heard.witnesses["cook"] == "partial"


def test_a_shout_is_told_to_the_next_room_without_its_words():
    _, _, rnd = rules_round()
    commands.run(rnd, "player", "talk", {"to": "everyone", "words": "Wolf!"})
    assert seen(rnd, "cook") == ["Someone shouts in the front."]


def test_earshot_is_world_data():
    world, state, _ = rules_round()
    world.rules.hearing[Volume.TALK] = Earshot(tiles=5)
    assert "guard" in audience(world, state, "player", Volume.TALK, ["guard"]).addressed


def test_someone_named_in_another_room_is_not_counted_unheard():
    world, state, _ = rules_round()
    assert audience(world, state, "player", Volume.TALK, ["cook"]).unheard == []


# ====================================================================== talking with


def test_default_audience_is_the_latest_exchange():
    _, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "A room?"})
    assert default_audience(rnd, "keeper", None) == ["player"]
    commands.run(rnd, "keeper", "talk", {"to": ["guard"], "words": "Sir?", "volume": "shout"})
    assert default_audience(rnd, "keeper", None) == ["guard"]  # turned to someone else: the exchange moved


def test_an_unheard_line_starts_no_exchange():
    _, _, rnd = rules_round()
    commands.run(rnd, "player", "talk", {"to": ["guard"], "words": "Sir?"})  # 4 tiles: not heard
    assert talking_with(rnd, "guard") == []


# ====================================================================== the reply checks


def test_the_interpreter_check_sends_back_a_line_its_listener_would_not_hear():
    _, _, rnd = rules_round()
    check = check_interpreter(rnd)
    far = InterpreterReply(kind="act", lines=[{"to": ["guard"], "words": "Sir?"}])
    assert "would not hear" in check(far)
    assert check(InterpreterReply(kind="act", move="guard", lines=[{"to": ["guard"], "words": "Sir?"}])) is None
    assert check(InterpreterReply(kind="act", lines=[{"to": ["guard"], "words": "Sir!", "volume": "shout"}])) is None


def test_the_npc_check_sends_back_words_its_listener_would_not_hear():
    _, _, rnd = rules_round()
    check = check_npc(rnd, "guard", "player")
    assert "would not hear" in check(NpcReply(words="Hm."))
    assert check(NpcReply(move="player", words="Hm.")) is None


def test_the_npc_check_sends_back_a_secret_someone_untrusted_would_overhear():
    _, state, rnd = rules_round()
    place(state, "player", BY_GUARD)
    state.characters["guard"].scores["player"] = 25  # trustful: he would tell her
    reply = NpcReply(command="talk", params={"to": ["player"]}, words="It is too quick to hit unless held still.")
    rnd.state.characters["keeper"].pos = (9, 3)  # 2 tiles from the guard: in earshot
    problem = check_npc(rnd, "guard", "player")(reply)
    assert problem and "keeper" in problem and "would hear" in problem
    whisper = NpcReply(command="talk", params={"to": ["player"], "volume": "whisper"},
                       words="It is too quick to hit unless held still.")
    assert check_npc(rnd, "guard", "player")(whisper) is None


def test_the_npc_check_judges_an_unnamed_audience_from_where_the_walk_ends():
    """Scenario (D47 live check): the innkeeper, mid-exchange in the hall, walked into the kitchen and spoke
    to the girl without naming her. Judged from the hall his words had a listener; said in the kitchen they
    had none, and the engine dropped them. The check now stands where the words will be said."""
    _, state, rnd = rules_round()
    place(state, "wolf", (8, 3))
    commands.run(rnd, "wolf", "talk", {"to": ["keeper"], "words": "Ale?"})
    assert talking_with(rnd, "keeper") == ["wolf"]
    place(state, "player", BY_COOK)  # in the back room
    walks_off = NpcReply(move="back", words="Supper's two coppers.")
    problem = check_npc(rnd, "keeper", None)(walks_off)
    assert problem and "reach no one" in problem
    assert state.characters["keeper"].pos == (8, 4)  # the check walked a scratch copy
    named = NpcReply(move="back", command="talk", params={"to": ["player"]}, words="Supper's two coppers.")
    assert check_npc(rnd, "keeper", None)(named) is None


def test_heard_after_walk_uses_the_walk():
    _, _, rnd = rules_round()
    assert heard_after_walk(rnd, "player", None, ["guard"], None).unheard == ["guard"]
    assert heard_after_walk(rnd, "player", "guard", ["guard"], None).unheard == []
    assert rnd.state.characters["player"].pos == (5, 3)  # the walk was on a scratch copy


# ====================================================================== what the models are told


def test_voice_docs_come_from_the_data():
    text = voice_docs(rules_world())
    assert "within 3 steps" in text and "only the people spoken to, within 1 step" in text


def test_in_earshot_lists_who_hears_an_ordinary_voice():
    _, _, rnd = rules_round()
    assert set(in_earshot(rnd, "player")) == {"wolf", "keeper"}


@pytest.mark.parametrize("bad", [{"tiles": -1}, {"tiles": 1, "colour": "red"}])
def test_earshot_rejects_bad_data(bad):
    with pytest.raises(ValueError):
        Earshot(**bad)


def test_the_npc_check_sends_back_an_answer_to_someone_who_has_left():
    """Sample run, round 8 (D49): the girl walked into the kitchen; the Hunter answered her from the hall
    without naming her. His default listener had gone, so the words reach no one: sent back, not refused."""
    _, state, rnd = rules_round()
    place(state, "player", BY_COOK)  # she has gone into the back room
    problem = check_npc(rnd, "guard", "player")(NpcReply(words="Hold still."))
    assert problem and "reach no one" in problem
    assert check_npc(rnd, "guard", "player")(NpcReply(move="player", words="Hold still.")) is None
