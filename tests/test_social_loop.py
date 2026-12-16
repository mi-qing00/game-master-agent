"""The agent loop of a social world, with scripted model replies: queue, routines, harness, endings, replay."""

import json
import time

from gm.core.dice import Dice
from gm.core.harness import call_model
from gm.core.llm import ModelReply
from gm.core.storage import SessionFiles
from gm.models.social_protocol import InterpreterReply, NpcReply
from gm.social.loop import SocialLoop, replay_round
from gm.social.round import believes, label
from gm.social.storage import read_social_events
from tests.social_support import Script, act, believe_all, fresh, place, play

NOTHING = act("inspect", params={"target": "fireplace"})  # a harmless player action: one round passes
# The player starts at (10, 5); the fireplace is in the hall, so inspecting it is always legal.


def _waits(n: int) -> list[dict]:
    return [NOTHING for _ in range(n)]


# ====================================================================== queue


def test_addressed_npc_replies_and_each_npc_acts_once():
    script = Script([act("talk", move="innkeeper", params={"to": ["innkeeper"], "words": "Hello"})],
                    npcs={(1, "innkeeper"): {"words": "Evening. Two pennies."}})
    loop = play(script)
    event = loop.state  # noqa: F841
    keys = [k for k in script.keys if ":npc:" in k]
    assert keys.count("r1:npc:innkeeper") == 1
    assert any("Two pennies" in m.text for m in loop.state.characters["player"].memory)


def test_queue_order_addressed_before_aims_and_fixed_ties():
    world, state = fresh()
    loop = SocialLoop(world, state, Script([act("talk", params={"to": "everyone", "words": "Listen, all!"})]),
                      dice=Dice(scripted=[10] * 9))
    acted = loop.run_round("shout").event.queue["acted"]
    assert acted[:3] == ["innkeeper", "hunter", "woodcutter"]  # addressed, in the fixed tie order


def test_budget_overflow_defers_to_next_round():
    world, state = fresh()
    world.rules.npc_calls_per_round = 1
    script = Script([act("talk", params={"to": "everyone", "words": "Everyone, listen!"}), NOTHING])
    loop = SocialLoop(world, state, script, dice=Dice(scripted=[10] * 20))
    first = loop.run_round("shout")
    assert first.event.queue["acted"] == ["innkeeper"]
    assert {d["npc"] for d in first.event.queue["deferred"]} >= {"hunter", "woodcutter"}
    second = loop.run_round("wait")
    assert second.event.queue["acted"][0] == "hunter"  # carried turns go first


def test_npc_talking_to_another_brings_it_into_the_next_wave():
    script = Script([NOTHING], npcs={(1, "woodcutter"): {"command": "talk", "params": {"to": ["hunter"]},
                                                          "words": "S-something scratches at the kitchen door..."}})
    world, state = fresh()
    acted = SocialLoop(world, state, script, dice=Dice(scripted=[10] * 9)).run_round("wait").event.queue["acted"]
    assert acted.index("woodcutter") < acted.index("hunter")


def test_an_npc_answers_whoever_addressed_it_when_its_call_was_built():
    """Review T3: the innkeeper speaks to the hunter earlier in the same wave. The hunter's call was built
    when the girl's shout addressed him, so his unnamed words still go to her, as his reply was checked."""
    script = Script([act("talk", params={"to": "everyone", "words": "Listen, all!"})],
                    npcs={(1, "innkeeper"): {"command": "talk", "params": {"to": ["hunter"]}, "words": "Put that gun away."},
                          (1, "hunter"): {"words": "Stay back from him, girl."}})
    world, state = fresh()
    event = SocialLoop(world, state, script, dice=Dice(scripted=[10] * 9)).run_round("shout").event
    hunter = next(line for line in event.lines if line["speaker"] == "hunter")
    assert hunter["to"] == ["player"]


# ====================================================================== routines


def test_schedules_run_without_a_model_call():
    script = Script(_waits(3))
    loop = play(script)
    assert loop.state.characters["chef"].pos != (3, 3)  # turn 3: carried stew to the fireplace
    assert not any(":npc:chef" in k and k.startswith("r1") for k in script.keys)


def test_hunter_schedule_skipped_when_he_received_the_wine():
    world, state = fresh()
    state.characters["hunter"].received.append("blackberry_wine")
    state.round = 6
    loop = SocialLoop(world, state, Script([NOTHING]), dice=Dice(scripted=[10] * 20))
    loop.run_round("wait")
    assert loop.state.characters["hunter"].pos == (13, 1)


def test_hunter_limps_to_the_chef_on_turn_seven():
    world, state = fresh()
    state.round = 6
    state.characters["chef"].pos = (3, 3)
    loop = SocialLoop(world, state, Script([NOTHING]), dice=Dice(scripted=[10] * 20))
    loop.run_round("wait")
    assert loop.state.characters["hunter"].pos[0] <= 5


def test_aims_call_the_npc_with_its_goal():
    script = Script(_waits(2))
    play(script)
    assert "r2:npc:innkeeper" in script.keys  # turn 2: ask the girl to pay
    assert "r1:npc:woodcutter" in script.keys  # turns 1-3: play the victim


# ====================================================================== harness and reliability


class Flaky:
    model = "flaky"

    def __init__(self, replies):
        self.replies = list(replies)

    def reply_for(self, key, messages, role):
        value = self.replies.pop(0)
        if isinstance(value, Exception):
            raise value
        if value == "slow":
            time.sleep(0.5)
            return ModelReply(text="{}")
        return ModelReply(text=value)


def test_invalid_reply_gets_one_retry_with_the_problem():
    llm = Flaky(['{"kind": "act", "command": "fly"}', '{"kind": "question", "intent": "who is here"}'])
    value, record = call_model(llm, key="k", role="planner", actor="player", why="t", version="v", system="s",
                               user="u", schema=InterpreterReply, default=None,
                               check=lambda r: "no such command" if r.command == "fly" else None)
    assert value.kind == "question" and record.outcome == "retried" and record.attempts == 2
    assert "no such command" in record.messages[-1]["content"]


def test_second_invalid_reply_falls_back_to_the_default():
    llm = Flaky(["not json", "still not json"])
    value, record = call_model(llm, key="k", role="npc", actor="chef", why="t", version="v", system="s", user="u",
                               schema=NpcReply, default="DEFAULT")
    assert value == "DEFAULT" and record.outcome == "default"


def test_timeout_and_exception_fall_back():
    value, record = call_model(Flaky(["slow"]), key="k", role="npc", actor="chef", why="t", version="v", system="s",
                               user="u", schema=NpcReply, default="D", timeout_s=0.1)
    assert value == "D" and record.outcome == "timeout"
    value, record = call_model(Flaky([RuntimeError("API down")]), key="k", role="npc", actor="chef", why="t",
                               version="v", system="s", user="u", schema=NpcReply, default="D")
    assert value == "D" and record.outcome == "error" and "API down" in record.error


def test_failed_npc_call_means_the_npc_does_nothing():
    class Broken(Script):
        def reply_for(self, key, messages, role):
            if ":npc:" in key:
                raise RuntimeError("boom")
            return super().reply_for(key, messages, role)

    script = Broken([act("talk", move="innkeeper", params={"to": ["innkeeper"], "words": "Hi"})])
    loop = play(script)
    assert loop.state.round == 1
    assert not any(m.kind == "said" for m in loop.state.characters["innkeeper"].memory)


def test_failed_narrator_gives_plain_system_lines():
    class Mute(Script):
        def reply_for(self, key, messages, role):
            if ":narrator:" in key:
                raise RuntimeError("narrator down")
            return super().reply_for(key, messages, role)

    world, state = fresh()
    loop = SocialLoop(world, state, Mute([NOTHING]), dice=Dice(scripted=[10] * 9))
    outcome = loop.run_round("look at the fire")
    assert outcome.event.narration_source == "fallback" and "Logs crackle" in outcome.narration


def test_failed_interpreter_asks_to_clarify_and_passes_no_time():
    world, state = fresh()
    loop = SocialLoop(world, state, Flaky(["garbage", "garbage"]), dice=Dice(scripted=[]))
    outcome = loop.run_round("??")
    assert outcome.event.narration_source == "clarify" and loop.state.round == 0


def test_invalid_model_output_never_changes_state():
    script = Script([NOTHING], npcs={(1, "woodcutter"): {"command": "shoot", "params": {"target": "hunter"}}})
    loop = play(script)
    assert loop.state.characters["hunter"].alive and loop.state.shots == 0


def test_refused_message_passes_no_time():
    world, state = fresh()
    loop = SocialLoop(world, state, Script([act("give", params={"item": "silver_cutlery", "target": "chef"})]),
                      dice=Dice(scripted=[]))
    outcome = loop.run_round("give the chef the silver")
    assert loop.state.round == 0 and not outcome.event.time_passed
    assert outcome.notices[0]["kind"] == "refusal"


def test_violent_attempt_is_declined_but_witnesses_react():
    script = Script([{"kind": "decline", "reason": "punch the hunter", "manner": "violent"}])
    loop = play(script)
    assert loop.state.round == 1
    assert loop.state.characters["hunter"].scores["player"] == 70  # provocation +30


def test_dice_are_deterministic_under_a_seed():
    import random

    a, b = Dice(random.Random(7)), Dice(random.Random(7))
    assert [a.roll(20) for _ in range(5)] == [b.roll(20) for _ in range(5)]


# ====================================================================== scripted runs, one per ending


def _clue_rounds():
    """Rounds 1-2 of the good route: pay the innkeeper (he tells about the bleeding hand), then tell the
    hunter. The hunter judges the claim, the clue chain fires, and he raises the rifle at the woodcutter."""
    player = [
        act("give", move="innkeeper", params={"item": "coin_purse", "target": "innkeeper"}),
        act("talk", move="hunter", params={"to": ["hunter"], "words": "The woodcutter's hand was dripping blood."},
            facts=[{"id": "f_left_hand_bleeds", "quote": "hand was dripping blood"}], persuade=True),
    ]
    npcs = {(1, "innkeeper"): {"command": "talk", "params": {"to": ["player"]},
                               "facts": [{"id": "f_left_hand_bleeds", "quote": "his left hand... dripping"}],
                               "words": "Thank you, miss. I saw his left hand... dripping."},
            (2, "hunter"): believe_all({"words": "Left arm. That's where I hit it."})}
    return player, npcs


def test_ending_hunters_night_held_still():
    player, npcs = _clue_rounds()
    player += [act("talk", move="innkeeper", params={"to": ["innkeeper"], "words": "Please, give me the rope."}),
               act("detain", move="woodcutter", params={"target": "woodcutter"})]
    npcs[(3, "innkeeper")] = {"command": "give", "params": {"item": "rope", "target": "player"},
                              "words": "Here. Be careful."}
    npcs[(3, "hunter")] = {"words": "Not yet. He'd dodge."}
    npcs[(4, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "hunters_night"
    assert not loop.state.characters["woodcutter"].alive


def test_ending_hunters_night_climbing():
    player, npcs = _clue_rounds()
    player += [act("talk", move="woodcutter", params={"to": ["woodcutter"], "words": "Grandmother is in the second room."},
                   facts=[{"id": "f_grandmother_room", "quote": "in the second room"}]),
               NOTHING]
    npcs[(3, "woodcutter")] = believe_all({"move": "innkeeper", "command": "talk", "params": {"to": ["innkeeper"]},
                                           "words": "C-could I have the stair key?", "persuade": True})
    npcs[(3, "innkeeper")] = {"command": "give", "params": {"item": "spare_key", "target": "woodcutter"}}
    npcs[(3, "hunter")] = {}
    npcs[(4, "woodcutter")] = {"move": "stairs", "command": "go_upstairs"}
    npcs[(4, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs), rolls=[15] * 50)
    assert loop.state.ending == "hunters_night"


def test_ending_wasted_bullet():
    player, npcs = _clue_rounds()
    player.append(NOTHING)
    npcs[(3, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    loop = play(Script(player, npcs))
    assert loop.state.ending == "wasted_bullet" and loop.state.characters["woodcutter"].alive


def test_ending_wrongful_ghost():
    punch = {"kind": "decline", "reason": "punch the hunter", "manner": "violent"}
    npcs = {(3, "hunter"): {"command": "shoot", "params": {"target": "player"}}}
    loop = play(Script([punch, punch, NOTHING], npcs))
    assert loop.state.ending == "wrongful_ghost"


def test_ending_frenzy():
    loop = play(Script([act("give", move="woodcutter", params={"item": "blackberry_wine", "target": "woodcutter"})]))
    assert loop.state.ending == "frenzy"


def test_ending_grandmother_by_the_stairs():
    player = [act("talk", move="woodcutter", params={"to": ["woodcutter"], "words": "She's in the second room."},
                  facts=[{"id": "f_grandmother_room", "quote": "second room"}]), NOTHING, NOTHING]
    npcs = {(1, "woodcutter"): believe_all(),
            (2, "innkeeper"): {"command": "unlock", "params": {"fixture": "stairs"}},
            (3, "woodcutter"): {"move": "stairs", "command": "go_upstairs"}}
    loop = play(Script(player + [NOTHING], npcs))
    assert loop.state.ending == "grandmother" and loop.state.round == 4


def test_ending_grandmother_at_the_blood_moon_peak():
    loop = play(Script(_waits(10)))
    assert loop.state.ending == "grandmother" and loop.state.round == 10


def test_good_route_raises_the_rifle_on_round_two():
    player, npcs = _clue_rounds()
    loop = play(Script(player, npcs))
    assert believes(loop.state, "hunter", "a_woodcutter_is_werewolf")
    assert label(loop.world, loop.state, "hunter", "woodcutter") == "hostile"
    assert any(s.name == "standoff" for s in loop.state.characters["hunter"].statuses)


# ====================================================================== replay


def test_recorded_session_replays_identically(tmp_path):
    player, npcs = _clue_rounds()
    player += [act("talk", move="innkeeper", params={"to": ["innkeeper"], "words": "The rope, please."}),
               act("detain", move="woodcutter", params={"target": "woodcutter"})]
    npcs[(3, "innkeeper")] = {"command": "give", "params": {"item": "rope", "target": "player"}}
    npcs[(4, "hunter")] = {"command": "shoot", "params": {"target": "woodcutter"}}
    world, state = fresh()
    files = SessionFiles("replay", saves_dir=tmp_path)
    loop = SocialLoop(world, state, Script(player, npcs), dice=Dice(scripted=[12, 7, 18, 3, 9, 14] * 5), files=files)
    for _ in range(6):  # bounded: a broken script must fail, not hang
        if not loop.ended:
            loop.run_round("(scripted)")
    events = read_social_events(files.events_path)
    assert len(events) == 4 and events[-1].state_after.ending == "hunters_night"
    for event in events:
        assert replay_round(world, event) == []
    assert (tmp_path / "replay" / "transcript.md").exists()
    assert json.loads((tmp_path / "replay" / "state.json").read_text())["ending"] == "hunters_night"


def test_replay_detects_a_tampered_log(tmp_path):
    world, state = fresh()
    files = SessionFiles("tamper", saves_dir=tmp_path)
    loop = SocialLoop(world, state, Script([act("give", move="innkeeper",
                                                params={"item": "coin_purse", "target": "innkeeper"})]),
                      dice=Dice(scripted=[10] * 9), files=files)
    loop.run_round("pay")
    event = read_social_events(files.events_path)[0]
    event.state_after.holders["cake"] = "hunter"
    assert "state_after differs" in replay_round(world, event)


def test_engine_walks_the_player_up_to_a_far_target():
    world, state = fresh()
    loop = SocialLoop(world, state, Script([act("give", params={"item": "coin_purse", "target": "innkeeper"})]),
                      dice=Dice(scripted=[10] * 9))
    outcome = loop.run_round("hand the innkeeper my purse")
    assert loop.state.holders["coin_purse"] == "innkeeper"
    assert any(r["kind"] == "fix" for r in outcome.event.records)


def test_npc_reply_that_skips_a_claim_is_retried():
    from gm.social.prompts.npc import check_npc
    from gm.social.round import add_claim
    from tests.social_support import make_round

    world, state = fresh()
    rnd = make_round(world, state)
    add_claim(rnd, "hunter", "a_chef_is_werewolf", "player")
    check = check_npc(rnd, "hunter", "player")
    assert "missing" in check(NpcReply(words="Hm."))
    assert check(NpcReply(words="Hm.", beliefs={"c1": "doubt"})) is None


def test_walking_over_to_do_something_threatening_is_not_itself_a_threat():
    """D20: the hunter, cooperative toward the girl, helps her tie the woodcutter down. Her threatening
    manner applies to the tie-down (after the helper check), not to the walk over."""
    world, state = fresh()
    state.characters["hunter"].scores["player"] = 0
    state.holders["rope"] = "player"
    place(state, "player", (12, 4))
    place(state, "hunter", (13, 1))
    script = Script([act("detain", move="woodcutter", params={"target": "woodcutter"}, manner="threatening")])
    loop = SocialLoop(world, state, script, dice=Dice(scripted=[10] * 9))
    loop.run_round("tie him")
    assert any(s.name == "held_still" for s in loop.state.characters["woodcutter"].statuses)
