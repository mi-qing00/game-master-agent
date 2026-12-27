"""What the terminal shows while a round runs (D50): demo mode reads each agent's decision (its intent and
the deed it chose, in plain words) beside what the engine allowed, and each agent that plays a character
wears that character's color. On the shipped inn, whose characters have colors and describe templates.
"""

import pytest

from gm.engine.models.protocol import NpcReply
from gm.engine.rules.steps import apply_npc_turn
from gm.frontends.cli import terminal as term
from gm.frontends.cli.display import DemoPrinter, printer
from gm.frontends.cli.screens import name_styles
from tests.social_support import fresh, make_round


@pytest.fixture
def demo():
    world, _ = fresh()
    term.set_names(name_styles(world))
    return DemoPrinter(world)


def call(source, actor, decision=None, outcome="ok", why="addressed: she spoke to you", **extra):
    return {"source": source, "data": {"actor": actor, "why": why, "outcome": outcome, "latency_ms": 4200,
                                       "decision": decision, **extra}}


def engine(**record):
    return {"source": "engine", "data": {"record": record}}


def test_an_npc_call_shows_its_intent_and_the_deed_in_words(demo):
    text, color, bold = demo.entry(call("npc", "hunter", {"intent": "keep him from running", "command": "detain",
                                                          "params": {"target": "woodcutter"}}, why="aim: x"))
    assert "The Hunter" in text and "aim" in text and "keep him from running" in text
    assert "→ levels the rifle at the Woodcutter and orders them not to move" in text  # its describe template
    assert "hunter" not in text and "woodcutter" not in text  # names, never ids
    assert color == "green" and not bold  # the Hunter's color


def test_a_walk_then_a_deed_and_words_alone_read_plainly(demo):
    walk = demo.line(call("npc", "chef", {"intent": "see who is hurt", "move": "woodcutter", "words": "Let me see."}))
    assert "→ walks over to the Woodcutter, then speaks" in walk
    quiet = demo.line(call("npc", "chef", {}))
    assert "(no intent given)" in quiet and "→ does nothing" in quiet


def test_the_interpreter_wears_its_own_teal_and_the_narrator_stays_dim(demo):
    text, color, _ = demo.entry(call("planner", "player", {"kind": "act", "intent": "test him with silver",
                                                           "command": "use", "params": {"item": "silver_knife",
                                                                                        "target": "woodcutter"}}))
    assert "test him with silver" in text and "→ holds the silver knife out to the Woodcutter" in text
    assert color == "interpreter" and term.AGENT_CODES[color] not in term.PALETTE.values()  # teal, no one's hue
    assert demo.entry(call("narrator", "narrator", None, summary="wrote 500 characters"))[1] is None


def test_a_witness_call_counts_its_beliefs_and_names_its_judgments(demo):
    text = demo.line(call("npc", "innkeeper", {"beliefs": {"c1": "believe", "c2": "doubt"},
                                               "judgments": [{"category": "spreads_panic", "toward": "hunter"}]},
                          why="witness: judges what it perceived"))
    assert "1 claim believed" in text and "1 claim doubted" in text and "The Hunter spreads panic" in text


def test_a_sent_back_reply_and_a_fallback_say_so(demo):
    assert "sent back once: named an unknown id" in demo.line(
        call("npc", "chef", {"intent": "x"}, outcome="retried", error="named an unknown id"))
    text, _, bold = demo.entry(call("npc", "chef", None, outcome="timeout", error="no reply within 30 s"))
    assert "nothing was done" in text and bold


def test_a_refused_attempt_shows_as_it_happens_with_its_own_problem(demo):
    """D53: each attempt is a live record; the call line no longer repeats what was already shown."""
    text, color, bold = demo.entry({"source": "attempt", "data": {
        "role": "npc", "actor": "chef", "attempt": 1, "problem": "your gesture hands over the knife", "final": False}})
    assert "The Chef" in text and "sent back" in text and "hands over the knife" in text
    assert color == demo.world.characters["chef"].color and not bold
    final = demo.entry({"source": "attempt", "data": {"role": "npc", "actor": "chef", "attempt": 2,
                                                      "problem": "still wrong", "final": True}})
    assert "refused again" in final[0] and final[2]
    retried = demo.line(call("npc", "chef", {"intent": "x"}, outcome="retried", error="e", errors=["e"]))
    assert "sent back once" not in retried
    fallback = demo.line(call("npc", "chef", None, outcome="default", error="e", errors=["a", "e"]))
    assert fallback.rstrip().endswith("nothing was done") and "default:" not in fallback


def test_an_npc_speaking_to_someone_by_name_reads_so(demo):
    assert "→ speaks to the Hunter" in demo.line(call("npc", "chef", {"words": "Here.", "to": ["hunter"]}))


def test_the_engine_line_shows_refusals_bold_and_skips_talk_and_beliefs(demo):
    text, color, bold = demo.entry(engine(kind="verdict", ok=False, actor="hunter", command="shoot",
                                          message="not held at gunpoint"))
    assert "✗ refused The Hunter: shoot, not held at gunpoint" in text and bold and color is None
    hers = demo.line(engine(kind="verdict", ok=False, actor="player", command="take", message="it is in the drawer",
                            told="you cannot see it"))
    assert "you cannot see it" in hers and "drawer" not in hers  # D64
    assert demo.entry(engine(kind="verdict", ok=True, actor="hunter", command="talk")) is None
    assert demo.entry(engine(kind="belief", who="hunter")) is None
    assert "The Hunter's Night" in demo.line(engine(kind="ending", ending="hunters_night"))


def test_every_level_takes_the_world():
    world, _ = fresh()
    for level in ("story", "demo", "debug"):
        printer(level, world)({"source": "save", "text": "", "data": {}})


def test_an_npc_intent_is_private():
    """Logged for the reader of the log; never said, seen or remembered in the story."""
    world, state = fresh()
    rnd = make_round(world, state)
    reply = NpcReply(intent="make the girl doubt the Hunter", words="Good evening.")
    apply_npc_turn(rnd, "woodcutter", reply, "player")
    assert all("doubt the Hunter" not in e.text for e in rnd.chronicle.events())
    assert any("Good evening" in e.text for e in rnd.chronicle.events())
    assert "intent" not in NpcReply().model_dump(mode="json", exclude_defaults=True)


def test_the_terminal_can_paint_every_color_a_world_may_choose():
    from gm.engine.models.world import CHARACTER_COLORS

    assert set(term.PALETTE) == set(CHARACTER_COLORS)
