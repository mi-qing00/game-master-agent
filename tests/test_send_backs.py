"""Format slips the code repairs with no retry, and what a real refusal tells the agent it can still do.

Runs on the small world built in code (tests/rules_world.py).
"""

import json

import pytest

from gm.agents.harness import RecordedClient, call_model, parse_json
from gm.engine.models.protocol import EVERYONE, InterpreterReply, Judgment, NpcReply, SpokenLine, fact_ids
from gm.engine.prompts.npc import check_npc
from gm.engine.rules.steps import apply_npc_turn
from gm.frontends.cli.display import DemoPrinter
from tests.rules_world import BY_COOK, BY_GUARD, fresh_rules, guard_with_keeper, rules_round
from tests.social_support import make_round, place

# ====================================================================== trailing commas


def test_a_trailing_comma_is_repaired_without_a_retry():
    raw = '```json\n{"words": "Hm.", "to": ["guard",\n], "params": {"a": 1, },\n}\n```'
    reply, record = call_model(RecordedClient({"k": raw}), key="k", role="npc", actor="a", why="w", version="v",
                               system="s", user="u", schema=NpcReply, default=NpcReply())
    assert reply.to == ["guard"] and reply.params == {"a": 1}
    assert record.outcome == "ok" and record.attempts == 1 and record.errors == []


@pytest.mark.parametrize("words", ['a list [1,2,] and {x,}', 'she said "stop,}" and left', 'a backslash \\', ',]\n, }'])
def test_the_repair_never_touches_text_inside_strings(words):
    assert parse_json('{"words": ' + json.dumps(words) + ', "to": ["a",],}') == {"words": words, "to": ["a"]}


@pytest.mark.parametrize("text", ['{"a": 1,, }', '{"a": [1,], "b" 2,}'])
def test_a_reply_still_broken_after_the_repair_raises_the_original_error(text):
    with pytest.raises(json.JSONDecodeError) as strict:
        json.loads(text)
    with pytest.raises(json.JSONDecodeError) as raised:
        parse_json(text)
    assert str(raised.value) == str(strict.value)


# ====================================================================== facts with no quote


@pytest.mark.parametrize("unquoted", [{"id": "f_fast", "quote": None}, {"id": "f_fast"}, {"id": "f_fast", "quote": " "},
                                      "f_fast"])
@pytest.mark.parametrize(("schema", "rest"), [(NpcReply, {}), (InterpreterReply, {"kind": "act"}),
                                              (SpokenLine, {"words": "I shot it."})])
def test_a_fact_with_no_quote_is_dropped_where_the_reply_is_parsed(schema, rest, unquoted):
    reply = schema.model_validate({**rest, "facts": [{"id": "f_shot_arm", "quote": "I shot it"}, unquoted]})
    assert fact_ids(reply.facts) == ["f_shot_arm"]


def test_words_that_give_away_a_kept_fact_are_sent_back_even_when_it_is_listed_with_no_quote():
    world, state = guard_with_keeper()
    reply = NpcReply(words="It is too quick to hit unless it is held still.", facts=["f_fast"])
    assert "f_fast" in check_npc(make_round(world, state), "guard", "player")(reply)


# ====================================================================== a "room" basis


@pytest.mark.parametrize("to", [["guard"], ["guard", "keeper"], "guard"])
def test_a_room_basis_on_named_people_is_cleared(to):
    line = SpokenLine(to=to, basis="room", words="Listen.")
    assert line.basis is None and line.to == to


@pytest.mark.parametrize("to", [EVERYONE, [EVERYONE], []])
def test_a_room_basis_stays_when_no_one_is_named(to):
    assert SpokenLine(to=to, basis="room", words="Listen.").basis == "room"


# ====================================================================== judgments


def test_a_judgment_outside_the_table_is_dropped_and_logged_not_sent_back():
    _, _, rnd = rules_round()
    reply = NpcReply(judgments=[Judgment(category="grudge", toward="player")])
    assert check_npc(rnd, "guard", "player")(reply) is None
    apply_npc_turn(rnd, "guard", reply, "player")
    assert any(r["kind"] == "dropped" and "grudge" in r["what"] for r in rnd.records)


# ====================================================================== what is still possible


def _hold(**kw):
    return NpcReply(command="detain", params={"target": "wolf"}, words="Hands where I can see them.", **kw)


def test_a_refusal_of_the_words_alone_says_the_deed_is_still_possible():
    world, state = fresh_rules()
    place(state, "player", BY_COOK)  # she has left the room
    problem = check_npc(make_round(world, state), "guard", None)(_hold(to=["player"]))
    assert "cannot talk" in problem and problem.endswith("detain is still possible")


def test_words_out_of_earshot_leave_the_deed_possible():
    world, state = fresh_rules()
    place(state, "player", (4, 4))
    problem = check_npc(make_round(world, state), "guard", None)(_hold(to=["player"], volume="whisper"))
    assert "would not hear" in problem and problem.endswith("detain is still possible")


def test_the_deed_is_judged_from_where_the_walk_ends():
    world, state = fresh_rules()
    place(state, "player", BY_COOK)
    give = {"command": "give", "params": {"item": "rifle", "target": "wolf"}, "words": "Take it.", "to": ["player"]}
    check = check_npc(make_round(world, state), "guard", None)
    assert "give is still possible" in check(NpcReply(move="wolf", **give))
    assert "still possible" not in check(NpcReply(**give))  # out of reach: the deed itself is refused


def test_a_refused_deed_is_not_called_possible():
    world, state = fresh_rules()
    place(state, "player", BY_COOK)
    state.holders["rifle"] = "keeper"
    check = check_npc(make_round(world, state), "guard", None)
    for reply in (_hold(to=["player"]), _hold(to=["wolf"])):
        problem = check(reply)
        assert "cannot detain" in problem and "still possible" not in problem


def test_refused_words_with_no_deed_promise_nothing():
    world, state = fresh_rules()
    place(state, "player", BY_COOK)
    problem = check_npc(make_round(world, state), "guard", None)(NpcReply(words="Girl!", to=["player"]))
    assert "cannot talk" in problem and "still possible" not in problem


def test_a_problem_that_refuses_neither_words_nor_deed_does_not_mention_the_deed():
    world, state = fresh_rules()
    place(state, "player", BY_GUARD)
    reply = _hold(to=["wolf"], facts=[{"id": "f_nope", "quote": "Hands where I can see them"}])
    problem = check_npc(make_round(world, state), "guard", None)(reply)
    assert "f_nope" in problem and "still possible" not in problem


# ====================================================================== demo mode


def test_demo_mode_shows_every_refusal_reason_whole(capsys):
    reason = "reason " * 60 + "the very end"
    show = DemoPrinter()
    for record in ({"source": "attempt", "data": {"role": "npc", "actor": "guard", "problem": reason, "final": False}},
                   {"source": "engine", "data": {"record": {"kind": "verdict", "ok": False, "actor": "guard",
                                                            "command": "shoot", "message": reason}}},
                   {"source": "npc", "data": {"actor": "guard", "why": "aim", "outcome": "error", "error": reason}}):
        assert reason in show.line(record)
        show(record)
        printed = capsys.readouterr().out
        assert "the very end" in " ".join(printed.split()) and max(map(len, printed.splitlines())) <= 88
