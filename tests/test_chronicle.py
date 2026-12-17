"""The chronicle (D44): one ordered event list per session, witnesses stamped when an event happens, views per
observer, turns from subscriptions, and the narrator's passage built from the player's view.

Built on the small world in code (tests/rules_world.py): the hero, the guard (watchful), the keeper and the
wolf in the front room; the cook in the back room.
"""

import json

import pytest

from gm.core.storage import SessionFiles, WorldMismatchError
from gm.models.social import QueuedTurn, Volume
from gm.social import commands
from gm.social.chronicle import NPC_EARLIER, NPC_NOW, ChronicleView, ViewConfig, perceived, sentence
from gm.social.display import DemoPrinter
from gm.social.engine import order_queue
from gm.social.prompts.narrator import RoundPassage
from gm.social.storage import open_social
from gm.social.witness import WitnessPolicy
from tests.rules_world import rules_round, rules_world
from tests.social_support import make_round, place

# ====================================================================== recording


def test_events_are_numbered_in_order_and_start_with_a_capital():
    _, state, rnd = rules_round()
    first = rnd.chronicle.record("notice", "the fire spits.", witnesses={"player": "full"})
    second = rnd.chronicle.record("notice", "the door creaks.", witnesses={"player": "full"})
    assert (first.seq, second.seq) == (0, 1) and first.text == "The fire spits."
    assert state.chronicle == []  # pending until the round is kept
    rnd.chronicle.commit()
    assert [e.seq for e in state.chronicle] == [0, 1]


def test_seq_continues_across_rounds():
    world, state, rnd = rules_round()
    rnd.chronicle.record("notice", "One.", witnesses={"player": "full"})
    rnd.chronicle.commit()
    nxt = make_round(world, state, number=2)
    assert nxt.chronicle.record("notice", "Two.", witnesses={"player": "full"}).seq == 1


def test_the_chronicle_closes_at_the_ending():
    _, _, rnd = rules_round()
    rnd.chronicle.record("ending", "The night ends.", witnesses={"player": "full"}, after_ending=True)
    assert rnd.chronicle.record("notice", "The guard raises the rifle.", witnesses={"player": "full"}) is None
    late = rnd.chronicle.record("said", 'The wolf said: "Why?"', witnesses={"player": "full"}, after_ending=True)
    assert late is not None  # last words are allowed after the ending
    assert any(r["kind"] == "chronicle_closed" for r in rnd.records)


def test_sentence_leaves_empty_text_alone():
    assert sentence("") == "" and sentence("a") == "A"


# ====================================================================== witnesses


def test_speech_is_full_for_listeners_and_partial_for_watchful_bystanders():
    _, _, rnd = rules_round()
    heard = WitnessPolicy().speech(rnd, "player", Volume.WHISPER, ["keeper"], everyone=False)
    assert heard.witnesses == {"player": "full", "guard": "partial"}  # the keeper is 3 tiles off: no whisper
    assert heard.unheard == ["keeper"] and heard.addressed == []
    place(rnd.state, "player", (7, 4))
    heard = WitnessPolicy().speech(rnd, "player", Volume.WHISPER, ["keeper"], everyone=False)
    assert heard.witnesses["keeper"] == "full" and heard.witnesses["guard"] == "partial"
    assert "wolf" not in heard.witnesses and "cook" not in heard.witnesses


def test_a_private_deed_is_seen_by_its_targets_and_watchful_people_only_if_broadcast():
    _, _, rnd = rules_round()
    policy = WitnessPolicy()
    assert set(policy.deed(rnd, "player", ["keeper"], "front", broadcast=False)) == {"player", "keeper"}
    assert set(policy.deed(rnd, "player", ["keeper"], "front", broadcast=True)) == {"player", "keeper", "guard"}


def test_afar_reaches_only_other_rooms():
    _, _, rnd = rules_round()
    assert WitnessPolicy().afar(rnd, "front") == {"cook": "partial"}


# ====================================================================== views


def test_a_partial_witness_sees_only_the_partial_text():
    _, _, rnd = rules_round()
    rnd.chronicle.record("said", 'The hero said to the keeper: "The wolf bleeds."',
                         partial="The hero speaks quietly with the keeper.",
                         witnesses={"player": "full", "keeper": "full", "guard": "partial"})
    assert ChronicleView("guard", NPC_NOW).texts(rnd) == ["The hero speaks quietly with the keeper."]
    assert ChronicleView("wolf", NPC_NOW).texts(rnd) == []


def test_a_partial_witness_of_an_event_without_partial_text_sees_nothing():
    _, _, rnd = rules_round()
    rnd.chronicle.record("notice", "The keeper pockets a coin.", witnesses={"guard": "partial"})
    assert ChronicleView("guard", NPC_NOW).texts(rnd) == []


def test_earlier_view_keeps_recent_rounds_and_only_important_older_ones():
    world, state, _ = rules_round()
    for number, importance in [(1, "low"), (2, "high"), (3, "low"), (4, "normal")]:
        rnd = make_round(world, state, number=number)
        rnd.chronicle.record("notice", f"Round {number}.", witnesses={"guard": "full"}, importance=importance)
        rnd.chronicle.commit()
        state.round = number
    rnd = make_round(world, state, number=5)
    texts = ChronicleView("guard", NPC_EARLIER).texts(rnd, dated=True)
    assert texts == ["(round 2) Round 2.", "(round 3) Round 3.", "(round 4) Round 4."]


def test_view_limit_keeps_the_latest():
    _, _, rnd = rules_round()
    for n in range(5):
        rnd.chronicle.record("notice", f"Beat {n}.", witnesses={"guard": "full"})
    assert ChronicleView("guard", ViewConfig(limit=2)).texts(rnd) == ["Beat 3.", "Beat 4."]


def test_perceived_reads_a_saved_chronicle():
    _, state, rnd = rules_round()
    rnd.chronicle.record("notice", "Rain.", witnesses={"cook": "full"})
    rnd.chronicle.commit()
    assert perceived(state.chronicle, "cook") == ["Rain."] and perceived(state.chronicle, "guard") == []


# ====================================================================== turns from subscriptions


def test_being_spoken_to_gives_a_turn_and_overhearing_does_not():
    _, _, rnd = rules_round()
    assert commands.run(rnd, "player", "talk", {"to": ["keeper"], "words": "A room, please."}).ok
    assert {q.npc for q in rnd.queue if q.why == "addressed"} == {"keeper"}
    assert not any(q.npc == "guard" for q in rnd.queue)


def test_a_reply_follows_the_line_it_answers():
    world = rules_world()
    queue = [QueuedTurn(npc="guard", why="addressed", detail="b", seq=7),
             QueuedTurn(npc="wolf", why="addressed", detail="a", seq=3),
             QueuedTurn(npc="guard", why="addressed", detail="c", seq=9)]
    ordered = order_queue(world, queue)
    assert [(q.npc, q.seq) for q in ordered] == [("wolf", 3), ("guard", 7)]


def test_a_shout_alarms_whoever_counts_it_alarming():
    _, _, rnd = rules_round()
    assert commands.run(rnd, "player", "talk", {"to": "everyone", "words": "Wolf!"}).ok
    assert any(q.npc == "guard" and q.why == "reaction" for q in rnd.queue)  # the guard's alarming list


# ====================================================================== rules and refusals


def test_a_rule_with_a_look_is_seen_by_the_room():
    _, state, rnd = rules_round()
    place(state, "player", (6, 2))
    state.holders["silver"] = "player"
    assert commands.run(rnd, "player", "use", {"item": "silver", "target": "wolf"}).ok
    looks = [e for e in rnd.chronicle.events() if e.kind == "rule"]
    assert looks and looks[0].text == "The wolf jerks back from the silver as if it burned."
    assert {"player", "guard", "keeper", "wolf"} <= set(looks[0].witnesses) and "cook" not in looks[0].witnesses


def test_a_refusal_is_seen_only_by_the_one_who_tried():
    _, _, rnd = rules_round()
    result = commands.run(rnd, "wolf", "give", {"item": "purse", "target": "keeper"})
    assert not result.ok
    refused = [e for e in rnd.chronicle.events() if e.kind == "refused"]
    assert refused and set(refused[-1].witnesses) == {"wolf"}


# ====================================================================== the narrator's passage


def _with_line(rnd, speaker="keeper", words="Rooms cost coin."):
    rnd.lines.append({"speaker": speaker, "to": ["player"], "listeners": ["player"], "words": words, "facts": [],
                      "manner": "calm", "everyone": False, "volume": "talk", "gesture": ""})
    rnd.chronicle.record("said", f'{speaker} said: "{words}"', witnesses=rnd.chronicle.policy.only(speaker, "player"),
                         actor=speaker, words=words, to=["player"], told=["player"], line=len(rnd.lines) - 1)


def test_the_passage_check_wants_each_slot_once_in_order():
    _, _, rnd = rules_round()
    _with_line(rnd)
    _with_line(rnd, "guard", "Stay back.")
    passage = RoundPassage(rnd, "player")
    assert passage.slots == [1, 2]
    assert passage.check("A.\n{L1}\nB.\n{L2}") is None
    assert "missing" in passage.check("{L1}")
    assert "more than once" in passage.check("{L1}{L1}{L2}")
    assert "not in EVENTS" in passage.check("{L1}{L2}{L3}")
    assert passage.check("{L2}{L1}") is not None


def test_the_engine_tells_the_round_when_the_narrator_fails():
    _, _, rnd = rules_round()
    rnd.chronicle.record("notice", "The fire spits.", witnesses={"player": "full"})
    _with_line(rnd)
    passage = RoundPassage(rnd, "player")
    parts = passage.render(passage.engine_text())
    assert parts[0] == ("prose", "The fire spits.") and parts[1][0] == "line"


def test_a_refused_deed_reaches_the_narrator_marked_refused():
    _, _, rnd = rules_round()
    assert not commands.run(rnd, "player", "give", {"item": "rope", "target": "keeper"}).ok
    assert any("you tried" in beat for beat in RoundPassage(rnd, "player").events())  # hers: D49


# ====================================================================== saves and display


def test_an_old_save_is_refused_by_name(tmp_path):
    world = rules_world()
    files = SessionFiles("old", saves_dir=tmp_path)
    files.state_path.parent.mkdir(parents=True, exist_ok=True)
    files.state_path.write_text(json.dumps({"format": "social", "schema_version": 1}))
    with pytest.raises(WorldMismatchError, match="--new"):
        open_social(files, world)


def test_demo_shows_one_line_per_agent_call():
    printer = DemoPrinter()
    line = printer.line({"source": "npc", "data": {"outcome": "retried", "actor": "guard", "why": "addressed: x",
                                                     "latency_ms": 2100, "error": "named an unknown id"}})
    assert line is not None and "guard" in line[0] and "sent back once" in line[0]
    assert printer.line({"source": "engine", "data": {"record": {"kind": "belief"}}}) is None


def test_the_narrator_is_told_which_deeds_are_hers():
    """D49: her own deeds come marked "you did" / "you tried", so the record's "the hero climbs..." is never
    told as someone beside her."""
    _, _, rnd = rules_round()
    commands.run(rnd, "player", "move", {"to": "hearth"})
    commands.run(rnd, "keeper", "move", {"to": "hearth"})
    commands.run(rnd, "player", "give", {"item": "rope", "target": "keeper"})  # she has no rope: refused
    events = RoundPassage(rnd, "player").events()
    keys = [next(iter(e)) for e in events]
    assert keys[0] == "you did" and "happened" in keys and "you tried" in keys
    assert "refused" not in keys
