"""The readable transcript shows what the model was given, what it said, and what the engine did."""

from gm.transcript import rebuild_transcript, transcript_path
from tests.test_agent import call, make_agent, narrate


def play(world, tmp_path):
    agent, _ = make_agent(
        world, tmp_path,
        [
            (call("interact", target="gate"), "The gate is far. I should try anyway."),
            (call("move", to="gate"), "Refused as too far. Walk there first."),
            call("interact", target="gate"),
            narrate("You heave the gate open."),
        ],
    )
    agent.run_turn("open the gate")
    return agent


def test_transcript_is_written_while_playing(world, tmp_path):
    agent = play(world, tmp_path)
    text = transcript_path(agent.files).read_text()
    for expected in [
        "# Game transcript",
        "System prompt",
        '## Turn 1 · "open the gate"',
        "### What the agent was given",
        "Observation: what the character perceives",
        "### Model call 1 · call `interact`",
        "> The gate is far. I should try anyway.",
        "❌ **REFUSED** `target_not_adjacent`",
        "Fed to the model: TOOL RESULT (refused: target_not_adjacent)",
        "✅ **LEGAL**",
        '`entities.gate.open`: false → true',
        "### Model call 4 · narrate",
        "### Narration · from the model",
        "> You heave the gate open.",
        "- You spot the goblin.",
    ]:
        assert expected in text, expected


def test_transcript_can_be_rebuilt_from_the_event_log(world, tmp_path):
    agent = play(world, tmp_path)
    live = transcript_path(agent.files).read_text()
    count = rebuild_transcript(agent.files, agent.system_prompt, agent.llm.model)
    rebuilt = transcript_path(agent.files).read_text()
    assert count == 1
    strip = lambda t: t.split("\n---\n", 1)[1]  # noqa: E731  (header has a timestamp)
    assert strip(live) == strip(rebuilt)


def test_every_model_call_records_what_it_was_fed(world, tmp_path):
    agent = play(world, tmp_path)
    calls = agent.files.events_path.read_text()
    assert calls.count('"input_messages"') == 4
