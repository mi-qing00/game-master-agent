"""The agent loop: the model decides, the engine executes, the model reads the result.

For one player input:
  1. Send the model the true state (OBSERVATION) and what the player typed.
  2. The model replies with a tool call or with narration.
  3. A tool call goes to the engine. The result, the monsters' replies and a
     fresh observation go back to the model, which picks again.
  4. Stop at narration, or after max_tool_calls tool calls (then ask for narration).
  5. Save state after every tool call; write one event line for the whole input.

The model never edits state. If it misbehaves (bad JSON, unknown tool, illegal
move, API failure), the engine and this loop contain it and log what happened.
"""

import datetime
from dataclasses import dataclass, field
from typing import Any

from gm.dice import Dice
from gm.engine import Game
from gm.llm import (
    NARRATE,
    LLMClient,
    ModelReply,
    build_system_prompt,
    observation_message,
    parse_action,
    tool_result_message,
)
from gm.models import SCHEMA_VERSION, Event, GameState, Step, World
from gm.scene import describe_scene
from gm.storage import SessionFiles, append_event, read_events

MAX_FORMAT_RETRIES = 2
RECENT_EXCHANGES = 3


@dataclass
class TurnOutcome:
    event: Event
    narration: str
    narration_source: str  # "model", "fallback" or "model_error"
    trace: list[dict[str, Any]] = field(default_factory=list)


def fallback_narration(steps: list[Step]) -> str:
    """Plain text built from engine results, used when the model fails to narrate."""
    if not steps:
        return "Nothing happens."
    lines = [steps[-1].player.result.message]
    lines += [call.result.message for call in steps[-1].monsters]
    return " ".join(lines)


class Agent:
    def __init__(
        self,
        world: World,
        files: SessionFiles,
        llm: LLMClient,
        dice: Dice | None = None,
        max_tool_calls: int = 3,
    ) -> None:
        self.world = world
        self.files = files
        self.llm = llm
        self.max_tool_calls = max_tool_calls
        state, self.resumed = files.open(world)
        self.game = Game(world, state, dice)
        self.system_prompt = build_system_prompt(world, max_tool_calls)

    @property
    def state(self) -> GameState:
        return self.game.state

    def opening_scene(self) -> str:
        """Step 0: templated from saved state, no model call."""
        return describe_scene(self.game.observe(), resumed=self.resumed)

    def _recent(self) -> list[str]:
        events = read_events(self.files.events_path)[-RECENT_EXCHANGES:]
        return [f"Player: {e.player_input}\nGame master: {e.narration}" for e in events if e.narration]

    def _call_model(self, messages: list[dict[str, str]], trace: list[dict[str, Any]]) -> ModelReply:
        reply = self.llm.reply(messages)
        trace.append(
            {
                "latency_ms": reply.latency_ms,
                "prompt_tokens": reply.prompt_tokens,
                "completion_tokens": reply.completion_tokens,
                "raw": reply.text,
                "reasoning": reply.reasoning,
            }
        )
        return reply

    def run_turn(self, player_input: str) -> TurnOutcome:
        observation = self.game.observe()
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": observation_message(observation, player_input, self._recent())},
        ]
        steps: list[Step] = []
        trace: list[dict[str, Any]] = []
        format_errors = 0
        narration: str | None = None
        source = "model"

        try:
            while narration is None:
                reply = self._call_model(messages, trace)
                messages.append({"role": "assistant", "content": reply.text})
                proposal, problem = parse_action(reply.text)

                if proposal is None:
                    format_errors += 1
                    trace[-1]["format_error"] = problem
                    if format_errors > MAX_FORMAT_RETRIES:
                        narration, source = fallback_narration(steps), "fallback"
                        break
                    messages.append(
                        {"role": "user", "content": f"FORMAT ERROR: {problem} Reply with one JSON object only."}
                    )
                    continue

                if proposal["action"] == NARRATE:
                    text = proposal["argument"].get("text")
                    if isinstance(text, str) and text.strip():
                        narration = text.strip()
                    else:
                        narration, source = fallback_narration(steps), "fallback"
                    break

                if len(steps) >= self.max_tool_calls:
                    # The model asked for a fourth tool: refuse and insist on narration once.
                    trace[-1]["refused"] = "tool limit reached"
                    if trace[-2:-1] and trace[-2].get("refused"):
                        narration, source = fallback_narration(steps), "fallback"
                        break
                    messages.append(
                        {
                            "role": "user",
                            "content": f"TOOL LIMIT: you have used {self.max_tool_calls} tools for this message. "
                            f'Reply now with {{"action": "{NARRATE}", "argument": {{"text": "..."}}}}.',
                        }
                    )
                    continue

                step = self.game.act(proposal)
                self.files.save(self.game.state)
                steps.append(step)
                payload = self._result_payload(step, used=len(steps))
                messages.append({"role": "user", "content": tool_result_message(payload)})

        except Exception as exc:  # network failure, rate limit after retries, bad key...
            narration = (
                f"(The game master could not reach the model: {type(exc).__name__}. "
                "Nothing else happened; your progress is saved.) " + (fallback_narration(steps) if steps else "")
            ).strip()
            source = "model_error"
            trace.append({"error": f"{type(exc).__name__}: {exc}"})

        event = Event(
            schema_version=SCHEMA_VERSION,
            session_id=self.files.session_id,
            index=self.files.next_event_index(),
            timestamp=datetime.datetime.now(datetime.UTC).isoformat(),
            player_input=player_input,
            observation=observation,
            steps=steps,
            narration=narration,
            trace={"model": self.llm.model, "narration_source": source, "calls": trace},
        )
        append_event(event, self.files.events_path)
        return TurnOutcome(event=event, narration=narration, narration_source=source, trace=trace)

    def _result_payload(self, step: Step, used: int) -> dict[str, Any]:
        result = step.player.result
        return {
            "tool_calls_used": f"{used} of {self.max_tool_calls}",
            "ok": result.ok,
            "reason": result.reason,
            "message": result.message,
            "data": result.data,
            "monsters": [
                {"actor": c.actor, "action": c.proposal.get("action"), "ok": c.result.ok, "message": c.result.message}
                for c in step.monsters
            ],
            "observation": self.game.observe(),
        }
