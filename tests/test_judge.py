"""The reaction judge (a judicator prototype: feedback only, it never denies) and the session review."""

import json

import pytest

from gm.agents.harness import RecordedClient
from gm.core.dice import Dice
from gm.engine.evals.judge import ReactionVerdict, flags, judge_turn, judge_user
from gm.engine.evals.review import CannotReview, engine_note, npc_turns, report
from gm.engine.session.loop import SocialLoop
from tests.rules_world import fresh_rules
from tests.social_support import Script, act

VERDICT = {"follows": "yes", "leak": "hint", "outside_knowledge": "none", "story": "suspense",
           "why": "His glance points at the wolf.", "quote": "eyes darting toward the wolf"}


def test_flags_name_the_faults_only():
    assert flags(ReactionVerdict(**VERDICT)) == ["leak (hint)"]
    assert flags(ReactionVerdict(**{**VERDICT, "leak": "none", "story": "stalls"})) == []
    bad = ReactionVerdict(**{**VERDICT, "follows": "no", "leak": "none", "outside_knowledge": "some"})
    assert flags(bad) == ["does not follow", "outside knowledge"]


def test_judge_reads_the_briefing_and_the_action():
    text = judge_user([{"role": "system", "content": "CARD"}, {"role": "user", "content": "SITUATION"}],
                      '{"words": "hi"}', "talk done")
    assert all(part in text for part in ("CARD", "SITUATION", '{"words": "hi"}', "talk done"))


def test_judge_turn_returns_a_verdict_or_none():
    briefing = [{"role": "system", "content": "c"}, {"role": "user", "content": "u"}]
    verdict, _ = judge_turn(RecordedClient({"k": json.dumps(VERDICT)}), key="k", actor="keeper",
                            briefing=briefing, action="{}")
    assert verdict.leak == "hint"
    failed, record = judge_turn(RecordedClient({"k": "nonsense", "k#2": "still nonsense"}), key="k",
                                actor="keeper", briefing=briefing, action="{}")
    assert failed is None and record.outcome == "default"


def _one_round(npcs):
    script = Script([act(move="keeper", lines=[{"to": ["keeper"], "words": "Is it safe here?"}])], npcs=npcs)
    world, state = fresh_rules()
    return world, SocialLoop(world, state, script, dice=Dice(scripted=[10] * 20)).run_round("(scripted)").event


def test_review_rebuilds_each_npc_prompt_from_the_log():
    world, event = _one_round({(1, "keeper"): {"words": "Rooms cost coin.", "gesture": "wipes the mug"}})
    keeper = next(t for t in npc_turns(world, event) if t.npc == "keeper")
    assert keeper.identical and "You play the keeper" in keeper.briefing[0]["content"]
    assert "Rooms cost coin." in keeper.reply and "talk done" in keeper.note
    keeper.verdict, keeper.flags = ReactionVerdict(**VERDICT), ["leak (hint)"]
    assert "Round 1: keeper (addressed) - FLAG leak (hint)" in report([keeper])


def test_engine_note_says_what_happened_to_the_reply():
    records = [{"kind": "verdict", "actor": "guard", "command": "talk", "ok": True, "message": "",
                "effects": {"listeners": ["player"]}}, {"kind": "no_audience", "npc": "guard"}]
    assert engine_note(records, "guard") == "talk done, heard by ['player']; no_audience"


def test_review_refuses_a_round_from_another_world_version():
    world, event = _one_round({})
    event.state_before.world_version = 99
    with pytest.raises(CannotReview):
        npc_turns(world, event)
