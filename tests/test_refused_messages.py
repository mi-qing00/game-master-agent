"""A message the game cannot carry out: she keeps her turn, and is told the real reason (roadmap M1b)."""

import pytest

from gm.core.dice import Dice
from gm.core.storage import SessionFiles
from gm.engine.models.protocol import InterpreterReply
from gm.engine.models.world import SocialWorld, Status
from gm.engine.rules.steps import new_social_state, refusal
from gm.engine.session.loop import SocialLoop, replay_round
from gm.engine.session.storage import open_social, read_social_events
from tests.rules_world import BY_KEEPER, fresh_rules, rules_world, rules_world_data
from tests.social_support import Script, act, make_round, place


def send(reading, retry=None):
    """One message whose reading is refused, then refused again: (loop, outcome)."""
    world = rules_world()
    loop = SocialLoop(world, new_social_state(world, "test"), Script([reading, retry or reading]), dice=Dice(scripted=[]))
    return loop, loop.run_round("(scripted)")


@pytest.mark.parametrize(("reading", "reason"), [
    (act("fly"), "that is not something you can do here"),
    (act("give", params={"item": "medicine"}), "it is not clear who or what you mean to give"),
    (act(move="moon"), "it is not clear where you want to go"),
    (act(lines=[{"to": ["nobody"], "words": "Hello."}]), "it is not clear whom you are speaking to"),
    (act(), "it is not clear what you want to do"),
])
def test_a_reading_refused_twice_tells_her_why_and_passes_no_time(reading, reason):
    loop, outcome = send(reading)
    assert outcome.narration == f"Nothing happened: {reason}."
    assert not outcome.time_passed and loop.state.round == 0


def test_a_listener_out_of_earshot_is_named_in_the_reason():
    far = act(lines=[{"to": ["guard"], "volume": "whisper", "basis": "named", "words": "Psst."}])
    _, outcome = send(far)
    assert "the guard would not hear a whisper from there" in outcome.narration


def test_a_reply_that_is_no_reading_at_all_keeps_the_plain_apology():
    _, outcome = send("not json")
    assert "I lost the thread" in outcome.narration


# ====================================================================== all of a message, or none of it (D64)


def told(reading, state=None):
    """Why the world refuses this reading, in the words she is given; None when all of it can happen."""
    world, start = fresh_rules()
    refused = refusal(make_round(world, state or start), InterpreterReply.model_validate(reading))
    return refused and refused.told


def test_a_refused_deed_takes_the_walk_and_the_words_with_it():
    world, state = fresh_rules()
    script = Script([act("give", move="keeper", params={"item": "rifle", "target": "keeper"},
                         lines=[{"to": ["keeper"], "words": "For you."}])])
    loop = SocialLoop(world, state, script, dice=Dice(scripted=[]))
    outcome = loop.run_round("I walk over, greet him and hand him the rifle")
    assert loop.state.model_dump(exclude={"last_refused"}) == state.model_dump(exclude={"last_refused"})
    assert outcome.narration.startswith("You can't do that: the hero is not holding the rifle.")
    assert script.keys == ["r1:interpreter:player"]  # no character and no narrator was asked


def test_a_line_one_named_listener_cannot_hear_refuses_the_message():
    world, state = fresh_rules()
    place(state, "player", BY_KEEPER)
    both = act(lines=[{"to": ["keeper", "wolf"], "volume": "whisper", "words": "Psst."}])
    assert told(both, state) == "the wolf would not hear a whisper from there."


def test_persuasion_that_fails_to_land_still_takes_the_round_and_rolls_once():
    world, state = fresh_rules()
    place(state, "player", BY_KEEPER)
    plea = act(lines=[{"to": ["keeper"], "words": "Please, help me.", "persuade": True}])
    loop = SocialLoop(world, state, Script([plea]), dice=Dice(scripted=[1]))
    outcome = loop.run_round("Please, help me.")
    assert outcome.time_passed and outcome.event.dice == [1]


# ====================================================================== the reason gives nothing away (D53, D64)


def hidden_lantern():
    """A world whose lantern is out of sight, in the stove in the back room, and gives itself to no one."""
    world, state = fresh_rules()
    world.items["lantern"].visible = False
    world.fixtures["stove"].on_arrive = []
    world.commands["take"] = world.commands["give"].model_copy(update={
        "name": "take", "params": {"item": "item"}, "aimed": None, "requires": [{"op": "within_reach", "item": "$item"}],
        "effects": [{"op": "transfer_item", "item": "$item", "to": "actor"}]})
    world.characters["player"].commands.append("take")
    return world, state


def test_a_refusal_never_says_where_a_hidden_item_lies():
    world, state = hidden_lantern()
    take = act("take", move="hearth", params={"item": "lantern"})
    refused = refusal(make_round(world, state), InterpreterReply.model_validate(take))
    assert refused.told == "the hero cannot see the lantern from here."
    world.items["lantern"].visible = True
    refused = refusal(make_round(world, state), InterpreterReply.model_validate(take))
    assert refused.told == "the hero cannot see the lantern from here."  # in the open, but in another room


def told_in(world, state, reading):
    refused = refusal(make_round(world, state), InterpreterReply.model_validate(reading))
    return refused and refused.told


def test_a_walk_the_engine_chose_is_not_named_when_it_is_blocked(monkeypatch):
    world, state = hidden_lantern()
    monkeypatch.setattr("gm.engine.rules.primitives.path_to", lambda *a: None)
    assert told_in(world, state, act("take", params={"item": "lantern"})) \
        == "the hero cannot get close enough to take right now."


@pytest.mark.parametrize("move", [None, "guard"])
def test_a_reason_about_herself_is_always_told(move):
    world, state = fresh_rules()
    state.characters["player"].statuses = [Status(name="detained", since=0)]
    give = act("give", move=move, params={"item": "medicine", "target": "guard"})
    assert told_in(world, state, give) == "the hero is detained."


@pytest.mark.parametrize("move", [None, "cook"])
def test_a_death_she_has_not_seen_is_not_told(move):
    world, state = fresh_rules()
    state.characters["cook"].alive = False
    give = act("give", move=move, params={"item": "medicine", "target": "cook"})
    assert told_in(world, state, give) == "the hero cannot see the cook from here."
    place(state, "player", (3, 2))
    assert told_in(world, state, give) == "the cook is dead."


def test_what_someone_holds_in_another_room_is_not_told():
    world, state = hidden_lantern()
    place(state, "player", (3, 1))  # in the back; the guard and his rifle are in the front
    take = act("take", move="front", params={"item": "rifle"})
    assert told_in(world, state, take) == "the hero cannot see the rifle from here."
    give = act("give", move="front", params={"item": "rifle", "target": "keeper"})
    assert told_in(world, state, give) == "the hero is not holding the rifle."  # and not whose hands it is in
    place(state, "player", (8, 2))
    assert told_in(world, state, act("take", params={"item": "rifle"})).endswith("It is in the guard's hands.")


@pytest.mark.parametrize("move", [None, "cellar"])
def test_the_state_of_a_door_in_another_room_is_not_told(move):
    world, state = fresh_rules()
    world.characters["player"].commands.append("unlock")
    state.fixtures["cellar"] = "unlocked"
    place(state, "player", (3, 1))
    unlock = act("unlock", move=move, params={"fixture": "cellar"})
    assert "locked" not in told_in(world, state, unlock).replace("unlock", "")


def test_the_reason_names_the_listener_she_walks_away_from():
    world, state = fresh_rules()
    place(state, "player", (3, 2))  # with the cook; the wolf is in the front
    line = [{"to": ["cook", "wolf"], "volume": "shout", "words": "Look!"}]
    assert told_in(world, state, act(move="front", lines=line)) == "the cook is not in the front with the hero."


def test_a_dead_listener_is_not_called_out_of_earshot():
    world, state = fresh_rules()
    state.characters["wolf"].alive = False
    assert told_in(world, state, act(lines=[{"to": ["wolf"], "words": "Hello?"}])) == "the wolf cannot hear anyone."


# ====================================================================== what is and is not refused (D64)


def test_a_line_to_no_one_named_needs_only_someone_who_can_hear_it():
    world, state = fresh_rules()
    place(state, "player", (8, 3))
    loop = SocialLoop(world, state, Script([act(lines=[{"to": ["keeper", "guard"], "words": "Good evening."}])]),
                      dice=Dice(scripted=[]))
    assert loop.run_round("Good evening").time_passed
    state = loop.state
    place(state, "player", (7, 4))
    place(state, "keeper", (8, 4))
    place(state, "guard", (4, 1))
    world.rules.hearing["talk"].tiles = 2
    more = {"words": "And another thing."}
    assert told_in(world, state, act(lines=[more])) is None
    place(state, "keeper", (4, 2))
    assert "would not hear" in told_in(world, state, act(lines=[more]))


@pytest.mark.parametrize("reading", [
    act("move"), act("move", params={"to": ["hearth"]}), act("move", move="hearth", params={"to": "stove"}),
    act("talk", params={"words": 5}), act("talk", params={"words": ["a"]}),
    act("talk", params={"words": "hi", "to": {"a": 1}})])
def test_a_reading_that_cannot_be_carried_out_whole_goes_back_and_never_costs_the_round(reading):
    world, state = fresh_rules()
    script = Script([reading])
    loop = SocialLoop(world, state, script, dice=Dice(scripted=[]))
    outcome = loop.run_round("hm")
    assert not outcome.time_passed and outcome.narration.startswith("Nothing happened: it is not clear")
    assert outcome.calls[0].attempts == 2


def test_a_rehearsed_walk_does_not_tell_her_who_is_missing_from_a_room_she_has_not_entered():
    data = rules_world_data()
    data["areas"]["front"]["x"] = [4, 6]
    data["areas"]["nook"] = {"x": [7, 9], "y": [1, 4], "description": "A nook."}
    world = SocialWorld.model_validate(data)
    state = new_social_state(world, "test")  # she is in the front with the wolf; the keeper is in the nook

    def told(to):
        reading = act(move="back", lines=[{"to": [to], "words": "Hello?"}])
        return refusal(make_round(world, state), InterpreterReply.model_validate(reading)).told

    assert told("keeper") == "the hero cannot see the keeper from here."
    assert told("wolf") == "the wolf is not in the back with the hero."  # he is in front of her eyes


# ====================================================================== what the interpreter remembers (D64)


class Listening(Script):
    """A script that keeps each briefing the interpreter was given."""

    def __init__(self, player):
        super().__init__(player)
        self.briefings = []

    def reply_for(self, key, messages, role):
        if ":interpreter:" in key:
            self.briefings.append(messages[-1]["content"])
        return super().reply_for(key, messages, role)


def test_refusals_never_push_the_real_rounds_out_and_a_session_resumes_and_replays(tmp_path):
    world, files = rules_world(), SessionFiles("s", saves_dir=tmp_path)
    greet = act(move="keeper", lines=[{"to": ["keeper"], "words": "Good evening, keeper."}])
    no = act("give", params={"item": "rifle", "target": "keeper"})

    def sit_down(script):
        state, _ = open_social(files, world)
        return SocialLoop(world, state, script, files=files, dice=Dice(scripted=[]))

    first = Listening([greet, no, no])
    loop = sit_down(first)
    for said in ("I greet the keeper", "refused one", "refused two"):
        loop.run_round(said)
    assert "I greet the keeper" in first.briefings[2] and "refused one" in first.briefings[2]

    second = Listening([no, greet, greet])
    resumed = sit_down(second)
    assert resumed.state == loop.state
    resumed.run_round("refused three")
    assert [m["said"] for m in resumed.state.recent] == ["I greet the keeper"]
    assert resumed.state.last_refused.said == "refused three"
    resumed.run_round("I greet him again")
    assert "I greet the keeper" in second.briefings[1] and "refused three" in second.briefings[1]
    assert "refused two" not in second.briefings[1]  # only the latest one is kept
    resumed.run_round("and once more")
    assert "refused" not in second.briefings[2].split("RECENT ROUNDS")[1]
    assert [m["said"] for m in resumed.state.recent] == ["I greet the keeper", "I greet him again", "and once more"]
    assert resumed.state.round == 3 and resumed.state.last_refused is None

    events = read_social_events(files.events_path)
    assert [e.time_passed for e in events] == [True, False, False, False, True, True]
    assert [replay_round(world, e) for e in events] == [[]] * 6
    assert open_social(files, world) == (resumed.state, True)


def test_a_replay_notices_a_change_in_what_the_interpreter_remembers(tmp_path):
    world, files = rules_world(), SessionFiles("s", saves_dir=tmp_path)
    state, _ = open_social(files, world)
    event = SocialLoop(world, state, Script([act(move="keeper")]), files=files,
                       dice=Dice(scripted=[])).run_round("I walk over").event
    event.state_after.recent[0]["said"] = "something else"
    assert replay_round(world, event) == ["state_after differs"]


def test_a_question_back_waits_beside_the_rounds_for_its_answer():
    world, state = fresh_rules()
    script = Listening([{"kind": "clarify", "question": "To whom: the guard or the keeper?"}, act(move="keeper")])
    loop = SocialLoop(world, state, script, dice=Dice(scripted=[]))
    loop.run_round("Good evening")
    loop.run_round("the keeper")
    assert "Good evening" in script.briefings[1] and "To whom: the guard or the keeper?" in script.briefings[1]
