"""Hearing and talking, on the small world built in code (tests/rules_world.py).

Front room: the hero (5, 3), the wolf (6, 1), the keeper (8, 4), the guard (9, 1, watchful). The cook is in
the back room. Talk carries 3 tiles, a whisper reaches only its listener next to the speaker, a shout the
room (D45). Who her lines go to, who overhears, and when an exchange ends.
"""

import pytest

from gm.engine.models.protocol import InterpreterReply, NpcReply
from gm.engine.models.world import Earshot, Volume
from gm.engine.prompts.interpreter import check_interpreter
from gm.engine.prompts.npc import check_npc
from gm.engine.prompts.views import in_earshot, voice_docs
from gm.engine.rules import commands
from gm.engine.rules.hearing import audience, steps, talking_with, volume_of
from gm.engine.rules.steps import (
    default_audience,
    player_action,
    refusal,
)
from tests.rules_world import (
    BY_COOK,
    BY_GUARD,
    BY_KEEPER,
    BY_WOLF,
    fresh_rules,
    group_round,
    hostile_guard,
    rules_round,
    rules_world,
)
from tests.social_support import make_round, persuasion_rolls, place, seen, verdicts

# ====================================================================== perception and conversations


def test_watchful_see_everything_others_only_what_is_aimed_at_them():
    _, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "give", {"item": "purse", "target": "keeper"})
    assert any("gives the purse" in t for t in seen(rnd, "guard"))  # watchful
    assert seen(rnd, "wolf") == []                                      # not watchful, not aimed at


def test_a_whisper_reaches_only_its_listener_and_the_watchful_see_it():
    _, state, rnd = rules_round()
    place(state, "player", BY_WOLF)
    commands.run(rnd, "player", "talk", {"to": ["wolf"], "words": "Are you hurt?", "volume": "whisper"})
    assert any("Are you hurt" in t for t in seen(rnd, "wolf"))
    assert not any("Are you hurt" in t for t in seen(rnd, "guard"))
    assert "The hero whispers to the wolf." in seen(rnd, "guard")  # watchful
    assert seen(rnd, "keeper") == []                                # not watchful


def test_talk_is_heard_within_three_tiles_and_seen_further_off():
    _, state, rnd = rules_round()  # the hero at (5, 3): the wolf 2 tiles off, the keeper 3, the guard 4
    commands.run(rnd, "player", "talk", {"to": ["wolf"], "words": "Are you hurt?"})
    assert any("Are you hurt" in t for t in seen(rnd, "keeper"))  # overheard: no turn
    assert "The hero talks quietly with the wolf." in seen(rnd, "guard")
    assert [q.npc for q in rnd.queue if q.why == "addressed"] == ["wolf"]


def test_two_exchanges_side_by_side_never_merge():
    world, state, rnd = rules_round()
    place(state, "player", BY_GUARD)
    commands.run(rnd, "player", "talk", {"to": ["guard"], "words": "Evening."})
    commands.run(rnd, "wolf", "talk", {"to": ["keeper"], "words": "Cold out."})
    assert talking_with(rnd, "player") == ["guard"] and talking_with(rnd, "guard") == ["player"]
    assert talking_with(rnd, "wolf") == ["keeper"]


def test_a_line_to_someone_out_of_earshot_is_said_but_does_not_reach_them():
    _, _, rnd = rules_round()  # the guard is 4 tiles from the hero
    commands.run(rnd, "player", "talk", {"to": ["guard"], "words": "Sir?"})
    assert not any("Sir?" in t for t in seen(rnd, "guard")) and not rnd.queue
    assert "The guard is too far away to hear the hero." in seen(rnd, "player")


def test_a_shout_reaches_the_room_and_only_its_sound_the_next_room():
    _, _, rnd = rules_round()
    commands.run(rnd, "player", "talk", {"to": "everyone", "words": "He's the wolf!"})
    heard = {c for c in rnd.state.characters if c != "player" and any("wolf!" in t for t in seen(rnd, c))}
    assert heard == {"guard", "keeper", "wolf"}
    assert seen(rnd, "cook") == ["Someone shouts in the front."]  # next door: the shout, not its words
    assert any(q.npc == "guard" and q.why == "reaction" for q in rnd.queue)  # a shout alarms him


def test_talking_with_ends_when_the_exchange_goes_quiet():
    world, state, rnd = rules_round()
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Hello"})
    rnd.chronicle.commit()
    assert talking_with(make_round(world, state, number=2), "keeper") == ["player"]  # engagement_rounds 1
    assert talking_with(make_round(world, state, number=3), "keeper") == []


def test_npc_words_call_only_named_listeners():
    _, state, rnd = rules_round()
    place(state, "player", BY_WOLF)
    commands.run(rnd, "player", "talk", {"to": ["wolf", "guard"], "words": "Evening."})
    rnd.queue.clear()
    commands.run(rnd, "wolf", "talk", {"to": ["player"], "words": "Evening."})
    assert rnd.queue == []  # the player is not queued; the guard was not named


def test_each_line_goes_to_the_person_it_was_said_to():
    _, _, rnd = rules_round()
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": ["wolf"], "words": "No, sorry."},
                                                           {"to": ["keeper"], "words": "A room, please."}]))
    assert [(line["to"], line["words"]) for line in rnd.lines] == [(["wolf"], "No, sorry."),
                                                                   (["keeper"], "A room, please.")]


def test_only_the_named_listener_is_persuaded_and_takes_a_turn():
    rnd = group_round(rolls=[12, 12])
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Please."}, persuade=True)
    assert [r["listener"] for r in rnd.records if r["kind"] == "persuasion"] == ["keeper"]
    assert [(q.npc, q.why) for q in rnd.queue] == [("keeper", "addressed")]


def test_overhearers_still_hear_and_remember():
    rnd = group_round()
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Is the cellar open?"})
    assert any("Is the cellar open?" in t for t in seen(rnd, "guard"))


def test_naming_only_herself_addresses_nobody():
    rnd = group_round(rolls=[20, 20])
    commands.run(rnd, "player", "talk", {"to": ["player"], "words": "Please help me!"}, persuade=True)
    assert not persuasion_rolls(rnd) and not rnd.queue
    assert rnd.lines[-1]["to"] == [] and not rnd.lines[-1]["everyone"]


def test_naming_someone_in_another_room_is_refused():
    _, _, rnd = rules_round(rolls=[20])
    commands.run(rnd, "player", "talk", {"to": ["cook"], "words": "Please help!"}, persuade=True)
    assert not verdicts(rnd)[-1]["ok"] and not persuasion_rolls(rnd)


def test_an_empty_to_goes_to_her_conversation():
    _, state, rnd = rules_round(rolls=[20, 20])
    place(state, "player", BY_KEEPER)
    commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "Good evening."})
    rnd.records.clear()
    rnd.queue.clear()
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": [], "words": "Can you help?", "persuade": True}]))
    assert [r["listener"] for r in persuasion_rolls(rnd)] == ["keeper"]


def test_her_unaddressed_line_with_no_conversation_is_said_to_the_room():
    _, _, rnd = rules_round(rolls=[10] * 6)
    player_action(rnd, InterpreterReply(kind="act", lines=[{"to": [], "words": "Is anyone awake?"}]))
    said = next(line for line in rnd.lines if line["speaker"] == "player")
    assert said["everyone"] and said["volume"] == "talk"  # to whoever hears her ordinary voice


def test_a_gunshot_is_heard_in_the_other_room():
    world, state = fresh_rules()
    hostile_guard(world, state, "keeper")
    place(state, "player", BY_COOK)
    rnd = make_round(world, state, number=2)
    commands.run(rnd, "guard", "shoot", {"target": "keeper"})
    assert any(t == "A gunshot cracks from the front." for t in seen(rnd, "player"))
    assert any("gunshot" in t for t in seen(rnd, "cook"))
    assert not any("gunshot" in t for t in seen(rnd, "wolf"))  # in the room: sees it, no echo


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
    assert problem and "go to no one" in problem
    assert state.characters["keeper"].pos == (8, 4)  # the check walked a scratch copy
    named = NpcReply(move="back", command="talk", params={"to": ["player"]}, words="Supper's two coppers.")
    assert check_npc(rnd, "keeper", None)(named) is None


def test_a_line_is_judged_from_where_her_walk_ends():
    _, _, rnd = rules_round()
    line = [{"to": ["guard"], "words": "Sir?"}]
    refused = refusal(rnd, InterpreterReply(kind="act", lines=line))
    assert refused.told == "the guard would not hear a talk from there."
    assert refusal(rnd, InterpreterReply(kind="act", move="guard", lines=line)) is None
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
    assert problem and "go to no one" in problem
    assert check_npc(rnd, "guard", "player")(NpcReply(move="player", words="Hold still.")) is None
