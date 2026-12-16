"""The readable transcript shows what each role was given, what it said, and what the engine did."""

from gm.tool_engine.transcript import rebuild_transcript, transcript_path
from tests.conftest import NEXT_TO_MERCHANT, move_to
from tests.test_agent import call, done, make_agent


def play(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path,
        [
            (call("interact", target="gate"), "The gate is far. I should try anyway."),
            (call("move", to="gate"), "Refused as too far. Walk there first."),
            call("interact", target="gate"),
            ("You heave the gate open.", "Paint the gate opening."),
        ],
    )
    agent.run_turn("open the gate")
    return agent


def test_transcript_is_written_while_playing(world, tmp_path):
    agent = play(world, tmp_path)
    text = transcript_path(agent.files).read_text()
    for expected in [
        "# Game transcript",
        "System prompts",
        '## Turn 1 · "open the gate"',
        "### 1. Planner · `interact`",
        "Fed to the model: TURN",
        "> The gate is far. I should try anyway.",
        "❌ **REFUSED** `target_not_adjacent`",
        "Fed to the model: RESULT (refused: target_not_adjacent)",
        "✅ **LEGAL**",
        '`entities.gate.open`: false → true',
        "that used the last action for this message; the planner is not asked again.",
        "### 4. Narrator",
        "Fed to the model: PLAYER SAID",
        "### Narration · from the narrator",
        "> You heave the gate open.",
        "- You spot the goblin.",
    ]:
        assert expected in text, expected


def test_npc_dialogue_section_lists_facts_shared(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path, [call("interact", target="merchant", say="hi"), done(), "I'm Odo.", "He waves."],
        prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT),
    )
    agent.run_turn('say "hi"')
    text = transcript_path(agent.files).read_text()
    assert "NPC voice (merchant)" in text
    assert "System prompt for this role" in text
    assert '**merchant** (talk, greet, facts shared: `intro`, `sword_teaser`): "I\'m Odo."' in text


def test_transcript_can_be_rebuilt_from_the_event_log(world, tmp_path):
    agent = play(world, tmp_path)
    live = transcript_path(agent.files).read_text()
    count = rebuild_transcript(agent.files, agent.system_prompt, agent.llm.model)
    rebuilt = transcript_path(agent.files).read_text()
    assert count == 1
    strip = lambda t: t.split("\n---\n", 1)[1]  # noqa: E731  (header has a timestamp)
    assert strip(live) == strip(rebuilt)
