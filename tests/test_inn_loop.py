"""The round loop with scripted model replies, on the small world built in code (tests/rules_world.py).

Waves and the queue, schedules and aims, retries and fallbacks, one scripted run per ending, and replay.
"""

import json
import random
import time

from gm.agents.client import ModelReply
from gm.agents.harness import call_model
from gm.core.dice import Dice
from gm.core.storage import SessionFiles
from gm.engine.models.protocol import InterpreterReply, NpcReply
from gm.engine.rules.chronicle import perceived
from gm.engine.rules.minds import believes, label
from gm.engine.session.loop import CLARIFY_DEFAULT, SocialLoop, recap, replay_round
from gm.engine.session.storage import read_social_events
from tests.rules_world import fresh_rules, guard_with_keeper, rules_world
from tests.social_support import Script, act, believe_all, make_round, pending_ids, place, play

NOTHING = act("inspect", params={"target": "hearth"})  # a harmless action in the front room: one round passes


def _loop(script, rolls=None, files=None, state=None):
    world, fresh_state = fresh_rules()
    return SocialLoop(world, state or fresh_state, script, dice=Dice(scripted=rolls or [10] * 40), files=files)


def _play(script, rolls=None):
    return play(script, rolls=rolls, world=rules_world())


# ====================================================================== waves and the queue


def test_addressed_npc_replies_and_each_npc_acts_once():
    script = Script([act("talk", move="keeper", params={"to": ["keeper"], "words": "Hello"})],
                    npcs={(1, "keeper"): {"words": "Evening. Two pennies."}})
    loop = _play(script)
    assert [k for k in script.keys if ":npc:" in k].count("r1:npc:keeper") == 1
    assert any("Two pennies" in text for text in perceived(loop.state.chronicle, "player"))


def test_queue_order_addressed_first_in_the_fixed_tie_order():
    acted = _loop(Script([act("talk", params={"to": "everyone", "words": "Listen, all!"})])).run_round(
        "shout").event.queue["acted"]
    assert acted[:3] == ["keeper", "guard", "wolf"]


def test_turns_past_the_budget_are_dropped_not_carried():
    loop = _loop(Script([act("talk", params={"to": "everyone", "words": "Everyone, listen!"}), NOTHING]))
    loop.world.rules.npc_calls_per_round = 1
    first = loop.run_round("shout")
    assert first.event.queue["acted"] == ["keeper"]
    assert {d["npc"] for d in first.event.queue["dropped"] if d["reason"] == "budget"} >= {"guard", "wolf"}
    # D44: next round nobody answers the old shout; the guard still sees it in his view of the chronicle.
    acted = loop.run_round("wait").event.queue["acted"]
    assert "guard" not in acted and "wolf" not in acted  # (the keeper's own aim falls on round 2)
    assert any("Everyone, listen!" in text for text in perceived(loop.state.chronicle, "guard"))


def test_npc_talking_to_another_brings_it_into_the_next_wave():
    script = Script([NOTHING], npcs={(1, "wolf"): {"command": "talk", "params": {"to": ["guard"]},
                                                   "words": "Something scratches at the back door."}})
    acted = _loop(script).run_round("wait").event.queue["acted"]
    assert acted.index("wolf") < acted.index("guard")


def test_an_npc_answers_whoever_addressed_it_when_its_call_was_built():
    script = Script([act("talk", params={"to": "everyone", "words": "Listen, all!"})],
                    npcs={(1, "keeper"): {"command": "talk", "params": {"to": ["guard"]}, "words": "Put it away."},
                          (1, "guard"): {"move": "player", "words": "Stay back from him."}})  # 4 tiles off
    event = _loop(script).run_round("shout").event
    assert next(line for line in event.lines if line["speaker"] == "guard")["to"] == ["player"]


def test_a_plea_walked_up_to_her_is_no_shout_and_alarms_no_one():
    script = Script([act(move="keeper", lines=[{"to": ["keeper"], "words": "Is it safe here?"}])],
                    npcs={(1, "wolf"): {"move": "player", "words": "A sip, please?", "persuade": True,
                                        "manner": "friendly"}})
    event = _loop(script).run_round("(scripted)").event
    plea = next(line for line in event.lines if line["speaker"] == "wolf")
    assert plea["to"] == ["player"] and plea["volume"] == "talk" and not plea["everyone"]
    assert not any(k.startswith("r1:npc:guard") for k in script.keys)


# ====================================================================== schedules and aims


def test_schedules_run_without_a_model_call():
    script = Script([NOTHING, NOTHING])
    loop = _play(script)
    assert loop.state.characters["cook"].pos != (2, 2)  # turn 2: walks to the hearth
    assert "r2:npc:cook" not in script.keys


def test_a_schedule_step_is_skipped_when_its_unless_holds():
    world, state = fresh_rules()
    state.characters["cook"].received.append("gift")
    state.round = 1
    loop = SocialLoop(world, state, Script([NOTHING]), dice=Dice(scripted=[10] * 20))
    loop.run_round("wait")
    assert loop.state.characters["cook"].pos == (2, 2)


def test_aims_call_the_npc_with_its_goal():
    script = Script([NOTHING, NOTHING])
    _play(script)
    assert "r2:npc:keeper" in script.keys and "r1:npc:keeper" not in script.keys


# ====================================================================== witnesses (D54)


def _overheard(witness_reply=None, rules=None):
    """The player tells the guard the wolf is the werewolf; the keeper, two tiles off, overhears it and gets no
    turn, so it judges in a witness call of its own. The wolf, the one accused, hears it too."""
    world, state = guard_with_keeper()
    if rules:
        world = world.model_copy(update={"rules": world.rules.model_copy(update=rules)})
    seen: dict[str, list] = {}

    def keeper(messages):
        seen["keeper"] = messages
        return witness_reply(messages) if witness_reply else {"beliefs": {c: "believe" for c in pending_ids(messages)}}

    script = Script([act("talk", params={"to": ["guard"], "words": "The wolf is the werewolf."},
                        facts=[{"id": "a_wolf", "quote": "The wolf is the werewolf"}])],
                    witnesses={(1, "keeper"): keeper})
    loop = SocialLoop(world, state, script, dice=Dice(scripted=[10] * 40))
    outcome = loop.run_round("tell the guard")
    return loop, script, outcome, seen


def test_a_bystander_judges_in_its_own_witness_call():
    loop, script, outcome, seen = _overheard()
    assert "r1:witness:keeper" in script.keys and not any(k.endswith(":witness:batch") for k in script.keys)
    assert believes(loop.state, "keeper", "a_wolf")
    assert outcome.event.invariants == []


def test_a_witness_call_shows_only_that_characters_own_mind():
    """One context per character: nobody else's goal, secret or temperament can reach the reply."""
    _, _, _, seen = _overheard()
    system, user = seen["keeper"][0]["content"], seen["keeper"][-1]["content"]
    assert "Get through the night paid." in system
    assert "Find the wolf." not in system + user and "Stay hidden." not in system + user


def test_the_turn_and_the_witness_call_judge_from_the_same_view():
    """D54: the briefing's mind and memory lines are one builder's output, wherever the character judges."""
    from gm.engine.prompts.judgment import JudgmentView
    from gm.engine.prompts.npc import npc_user, witness_user

    world, state = guard_with_keeper()
    rnd = make_round(world, state)
    from gm.engine.rules.minds import add_claim

    add_claim(rnd, "keeper", "a_wolf", "player")
    view = JudgmentView(rnd, "keeper")
    lines = view.mind_lines() + view.memory_lines()
    for briefing in (npc_user(rnd, "keeper", "addressed", "x"), witness_user(rnd, "keeper")):
        assert all(line in briefing.splitlines() for line in lines)


def test_the_accused_gets_no_claim_about_itself():
    loop, _, outcome, _ = _overheard()
    assert not any(c.fact == "a_wolf" for c in loop.state.characters["wolf"].claims)
    assert any(r["kind"] == "claim_skipped" and r["who"] == "wolf" for r in outcome.event.records)


def test_witness_calls_have_their_own_budget():
    loop, script, outcome, _ = _overheard(rules={"witness_calls_per_round": 0})
    assert not any(":witness:" in k for k in script.keys)
    assert any(c.fact == "a_wolf" for c in loop.state.characters["keeper"].claims)  # waits for its next call
    assert any(r["kind"] == "queue" and r.get("skipped_witnesses") == ["keeper"] for r in outcome.event.records)


def test_a_witness_reply_missing_a_verdict_is_sent_back_and_a_foreign_judgment_is_not():
    from gm.engine.models.protocol import WitnessReply
    from gm.engine.prompts.npc import check_witness
    from gm.engine.rules.minds import add_claim

    world, state = guard_with_keeper()
    rnd = make_round(world, state)
    claim = add_claim(rnd, "keeper", "a_wolf", "player")
    check = check_witness(rnd, "keeper")
    foreign = [{"category": "no_such_judgment", "toward": "wolf"}]  # the engine drops and logs it
    problem = check(WitnessReply(judgments=foreign))
    assert claim.id in problem and "no_such_judgment" not in problem
    assert check(WitnessReply(beliefs={claim.id: "doubt"}, judgments=foreign)) is None


def test_a_deed_done_in_anger_reads_so_in_the_chronicle():
    loop = _play(Script([act(move="guard", manner="violent")]))
    assert any("(violent)" in line for line in perceived(loop.state.chronicle, "guard"))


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
    value, record = call_model(Flaky(["not json", "still not json"]), key="k", role="npc", actor="cook", why="t",
                               version="v", system="s", user="u", schema=NpcReply, default="DEFAULT")
    assert value == "DEFAULT" and record.outcome == "default"


def test_each_refused_attempt_keeps_its_problem_and_is_heard_as_it_happens():
    """D53: the first problem was overwritten by the second, and the live log saw neither attempt."""
    heard = []
    llm = Flaky(['{"command": "fly"}', '{"command": "swim"}'])
    value, record = call_model(llm, key="k", role="npc", actor="cook", why="t", version="v", system="s", user="u",
                               schema=NpcReply, default="D", check=lambda r: f"no {r.command}",
                               on_attempt=heard.append)
    assert value == "D" and record.errors == ["no fly", "no swim"]
    assert [(h["attempt"], h["problem"], h["final"]) for h in heard] == [(1, "no fly", False), (2, "no swim", True)]


def test_every_field_problem_is_reported_at_once():
    llm = Flaky(['{"volume": "scream", "manner": "sly"}', '{}'])
    _, record = call_model(llm, key="k", role="npc", actor="cook", why="t", version="v", system="s", user="u",
                           schema=NpcReply, default=None)
    assert "volume" in record.errors[0] and "manner" in record.errors[0]


def test_a_long_intent_is_trimmed_not_refused():
    llm = Flaky([json.dumps({"intent": "keep her talking " * 20})])
    value, record = call_model(llm, key="k", role="npc", actor="cook", why="t", version="v", system="s", user="u",
                               schema=NpcReply, default=None)
    assert record.outcome == "ok" and len(value.intent) <= 120 and value.intent.endswith("…")
    assert record.notes == ["intent trimmed to length"]


def test_timeout_and_exception_fall_back():
    value, record = call_model(Flaky(["slow"]), key="k", role="npc", actor="cook", why="t", version="v", system="s",
                               user="u", schema=NpcReply, default="D", timeout_s=0.1)
    assert value == "D" and record.outcome == "timeout"
    value, record = call_model(Flaky([RuntimeError("API down")]), key="k", role="npc", actor="cook", why="t",
                               version="v", system="s", user="u", schema=NpcReply, default="D")
    assert value == "D" and record.outcome == "error" and "API down" in record.error


def test_failed_npc_call_means_the_npc_does_nothing():
    class Broken(Script):
        def reply_for(self, key, messages, role):
            if ":npc:" in key:
                raise RuntimeError("boom")
            return super().reply_for(key, messages, role)

    loop = _play(Broken([act("talk", move="keeper", params={"to": ["keeper"], "words": "Hi"})]))
    assert loop.state.round == 1
    assert not any(e.kind == "said" and e.actor == "keeper" for e in loop.state.chronicle)


def test_failed_narrator_gives_plain_system_lines():
    class Mute(Script):
        def reply_for(self, key, messages, role):
            if ":narrator:" in key:
                raise RuntimeError("narrator down")
            return super().reply_for(key, messages, role)

    outcome = _loop(Mute([NOTHING])).run_round("look at the fire")
    assert outcome.event.narration_source == "fallback" and outcome.narration


def test_a_failed_interpreter_call_is_honest_and_passes_no_time():
    class Broken:
        def reply(self, *args, **kwargs):
            raise RuntimeError("down")

    world, state = fresh_rules()
    loop = SocialLoop(world, state, Broken(), dice=Dice(scripted=[10] * 5), timeout_s=1)
    outcome = loop.run_round("hello")
    assert outcome.source == "clarify" and outcome.narration == CLARIFY_DEFAULT.question
    assert "nothing happened" in outcome.narration
    assert not outcome.time_passed and loop.state.round == 0
    garbled = _loop(Flaky(["garbage", "garbage"]))
    assert garbled.run_round("??").event.narration_source == "clarify" and garbled.state.round == 0


def test_invalid_model_output_never_changes_state():
    loop = _play(Script([NOTHING], npcs={(1, "wolf"): {"command": "shoot", "params": {"target": "guard"}}}))
    assert loop.state.characters["guard"].alive and loop.state.shots == 0


def test_refused_message_passes_no_time():
    loop = _loop(Script([act("give", params={"item": "silver", "target": "cook"})]), rolls=[])
    outcome = loop.run_round("give the cook the silver")
    assert loop.state.round == 0 and not outcome.event.time_passed
    assert "You can't do that" in outcome.narration and "not holding" in outcome.narration


def test_a_violent_attempt_no_rule_allows_never_happened():
    """D64: nobody saw it, so nobody reacts; only what can happen is appraised."""
    loop = _play(Script([{"kind": "decline", "reason": "punch the guard", "manner": "violent"}]))
    assert loop.state.round == 0
    assert loop.state.characters["guard"].scores["player"] == 40


def test_engine_walks_the_player_up_to_a_far_target():
    loop = _loop(Script([act("give", params={"item": "purse", "target": "keeper"})]))
    outcome = loop.run_round("hand the keeper my purse")
    assert loop.state.holders["purse"] == "keeper"
    assert any(r["kind"] == "fix" for r in outcome.event.records)


def test_walking_over_to_do_something_threatening_is_not_itself_a_threat():
    """D20: her threatening manner applies to the tie-down (after the helper check), not to the walk over."""
    world, state = fresh_rules()
    state.characters["guard"].scores["player"] = 0
    state.holders["rope"] = "player"
    place(state, "player", (5, 2))
    loop = SocialLoop(world, state, Script([act("detain", move="wolf", params={"target": "wolf"},
                                                manner="threatening")]), dice=Dice(scripted=[10] * 9))
    loop.run_round("tie him")
    assert any(s.name == "held_still" for s in loop.state.characters["wolf"].statuses)


def test_gruff_talk_two_rounds_running_counts_once():
    gruff = {"command": "talk", "params": {"to": ["player"]}, "words": "Keep back.", "manner": "threatening"}
    hello = act("talk", move="guard", params={"to": ["guard", "keeper"], "words": "Hello."})
    for window, counted in ((3, 1), (0, 2)):
        loop = _loop(Script([hello, hello], {(1, "guard"): gruff, (2, "guard"): gruff}))
        loop.world.rules.manner_repeat_rounds = window
        start = loop.state.characters["keeper"].scores["guard"]
        loop.run_round("one")
        loop.run_round("two")
        assert loop.state.characters["keeper"].scores["guard"] == start + 30 * counted


def test_verdicts_on_non_claims_are_one_quiet_record():
    script = Script([act("talk", move="guard", params={"to": ["guard"], "words": "Hello."})],
                    {(1, "guard"): {"words": "Hm.", "beliefs": {"a_cook": "doubt", "a_guard": "doubt"}}})
    event = _loop(script).run_round("(scripted)").event
    assert not any(r["kind"] == "dropped" for r in event.records)
    ignored = [r for r in event.records if r["kind"] == "ignored"]
    assert len(ignored) == 1 and len(ignored[0]["ids"]) == 2


def test_unnamed_you_goes_to_whom_she_last_spoke_to():
    from gm.engine.prompts.interpreter import interpreter_user

    loop = _loop(Script([act("talk", params={"to": ["keeper"], "words": "For my room."})]))
    loop.run_round("(scripted)")
    assert loop.state.recent[-1]["spoke_to"] == ["keeper"]
    rnd = make_round(loop.world, loop.state, number=2)
    assert '"you last spoke to": ["keeper"]' in interpreter_user(rnd, '"What did you see?"')


def test_dice_are_deterministic_under_a_seed():
    a, b = Dice(random.Random(7)), Dice(random.Random(7))
    assert [a.roll(20) for _ in range(5)] == [b.roll(20) for _ in range(5)]


# ====================================================================== one scripted run end to end
# Each shoot case's ending is checked once, in test_rules_shooting.py; each story ending on the real inn in
# test_inn_world.py. Here one full route runs through the loop, and the round limit ends the night.


def _clue_rounds():
    """Pay the keeper (he tells about the bloody hand), then tell the guard. He believes it and the clue chain
    turns him hostile to the wolf; what he does about it is his own next move (D46)."""
    player = [
        act("give", move="keeper", params={"item": "purse", "target": "keeper"}),
        act("talk", move="guard", params={"to": ["guard"], "words": "The wolf's hand was bloody."},
            facts=[{"id": "f_bloody_hand", "quote": "hand was bloody"}], persuade=True),
    ]
    # D45: the guard and the wolf stand within earshot of the counter, so the keeper whispers his secret.
    npcs = {(1, "keeper"): {"command": "talk", "params": {"to": ["player"], "volume": "whisper"},
                            "facts": [{"id": "f_bloody_hand", "quote": "his hand was bloody"}],
                            "words": "Thank you. I saw his hand was bloody."},
            (2, "guard"): believe_all({"words": "The arm. That's where I hit it."})}
    return player, npcs


def test_believing_turns_him_hostile_and_his_enmity_gives_him_the_next_turn():
    player, npcs = _clue_rounds()
    player.append(NOTHING)
    turns = []
    npcs[(3, "guard")] = lambda messages: turns.append(messages) or {}
    loop = _play(Script(player, npcs))
    assert believes(loop.state, "guard", "a_wolf")
    assert label(loop.world, loop.state, "guard", "wolf") == "hostile"
    assert not any(s.name == "standoff" for s in loop.state.characters["guard"].statuses)  # nothing raised for him
    assert turns and "Someone in this room has become your enemy." in turns[0][-1]["content"]


def _held_still_route():
    player, npcs = _clue_rounds()
    player += [act("talk", move="keeper", params={"to": ["keeper"], "words": "The rope, please."}),
               act("detain", move="wolf", params={"target": "wolf"}), NOTHING]
    npcs[(3, "keeper")] = {"command": "give", "params": {"item": "rope", "target": "player"}, "words": "Here."}
    npcs[(3, "guard")] = {"move": "wolf", "command": "use", "params": {"item": "bullet", "target": "wolf"},
                          "words": "Hold still."}  # the silver test exposes him (D42)
    npcs[(4, "guard")] = {"command": "detain", "params": {"target": "wolf"}}  # the rifle raised: shoot waits a round
    npcs[(5, "guard")] = {"command": "shoot", "params": {"target": "wolf"}}
    return player, npcs


def test_ending_held_still_is_good():
    loop = _play(Script(*_held_still_route()))
    assert loop.state.ending == "good" and not loop.state.characters["wolf"].alive


def test_ending_at_the_round_limit():
    loop = _play(Script([NOTHING] * 5))
    assert loop.state.ending == "peak" and loop.state.round == 5


# ====================================================================== replay


def test_recorded_session_replays_identically(tmp_path):
    world, state = fresh_rules()
    files = SessionFiles("replay", saves_dir=tmp_path)
    loop = SocialLoop(world, state, Script(*_held_still_route()), dice=Dice(scripted=[12, 7, 18, 3, 9, 14] * 5),
                      files=files)
    for _ in range(6):  # bounded: a broken script must fail, not hang
        if not loop.ended:
            loop.run_round("(scripted)")
    events = read_social_events(files.events_path)
    assert len(events) == 5 and events[-1].state_after.ending == "good"
    for event in events:
        assert replay_round(world, event) == []
    assert (tmp_path / "replay" / "transcript.md").exists()
    assert json.loads((tmp_path / "replay" / "state.json").read_text())["ending"] == "good"


def test_replay_detects_a_tampered_log(tmp_path):
    world, state = fresh_rules()
    files = SessionFiles("tamper", saves_dir=tmp_path)
    loop = SocialLoop(world, state, Script([act("give", move="keeper", params={"item": "purse", "target": "keeper"})]),
                      dice=Dice(scripted=[10] * 9), files=files)
    loop.run_round("pay")
    event = read_social_events(files.events_path)[0]
    event.state_after.holders["gift"] = "guard"
    assert "state_after differs" in replay_round(world, event)


# ====================================================================== what she heard last round (D39)


def test_the_interpreter_is_told_what_she_heard_last_round():
    seen = {}

    def second(messages):
        seen["prompt"] = messages[-1]["content"]
        return NOTHING

    script = Script([act("talk", params={"to": ["keeper"], "words": "Evening."}), second],
                    npcs={(1, "keeper"): {"words": "Rooms cost coin."}})
    loop = _play(script)
    heard = loop.state.recent[0]["heard"]
    assert heard == [{"from": "keeper", "to": ["you"], "words": "Rooms cost coin."}]
    assert "Rooms cost coin." in seen["prompt"] and '"spoke to you last": ["keeper"]' in seen["prompt"]


def test_the_recap_leaves_out_lines_she_did_not_hear():
    world, state = fresh_rules()
    place(state, "player", (2, 4))  # the back room
    rnd = make_round(world, state, number=1)
    only = rnd.chronicle.policy.only
    rnd.chronicle.record("said", 'The wolf said to the guard: "Cold."', witnesses=only("wolf", "guard"),
                         actor="wolf", words="Cold.", to=["guard"], told=["guard"])
    rnd.chronicle.record("said", 'The cook said to everyone: "Soup!"', witnesses=only("cook", "player"),
                         actor="cook", words="Soup!", to=[], told=["player"], everyone=True, shout=True)
    assert recap(rnd)["heard"] == [{"from": "cook", "to": "everyone", "words": "Soup!"}]


def test_a_refused_reading_is_in_the_live_log_and_the_transcript(tmp_path):
    """D53: the refused attempt is a live record the moment it is refused, and the transcript shows each attempt
    beside its own problem."""
    seen = []
    world, state = fresh_rules()
    files = SessionFiles("attempts", saves_dir=tmp_path)
    loop = SocialLoop(world, state, Script([act("fly"), NOTHING]), dice=Dice(scripted=[10] * 40), files=files,
                      listeners=[seen.append])
    loop.run_round("fly away")
    attempts = [r for r in seen if r["source"] == "attempt"]
    assert len(attempts) == 1 and "fly" in attempts[0]["data"]["problem"]
    calls = [i for i, r in enumerate(seen) if r["source"] == "planner"]
    assert seen.index(attempts[0]) < calls[0]  # heard before the call's own record
    transcript = (files.folder / "transcript.md").read_text()
    assert "attempt 1:" in transcript and "refused: command 'fly'" in transcript
