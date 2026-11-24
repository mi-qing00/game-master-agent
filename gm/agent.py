"""The agent loop: the model decides, the engine executes, the model reads the result.

For one player input:
  1. Send the model what the character perceives (OBSERVATION) and what the player typed.
  2. The model replies with a tool call, a decline, or narration.
  3. A tool call or decline goes to the engine. The result, the monsters' replies, the
     player-facing notices and a fresh observation go back to the model, which picks again.
  4. The engine's mode sets the budget: up to 3 tool calls in exploration, 1 in combat,
     0 once the game has ended. Past the budget the model is told to narrate.
  5. Save state after every tool call; log one event and one readable transcript entry.

When the game ends (victory or defeat) the CLI calls `epilogue()`, which narrates a closing
scene from a summary the engine builds out of the event log.
"""

import datetime
import json
from dataclasses import dataclass, field
from typing import Any

from gm.dice import Dice
from gm.engine import Game
from gm.llm import (
    EPILOGUE_PROMPT,
    NARRATE,
    LLMClient,
    ModelReply,
    build_system_prompt,
    observation_message,
    parse_action,
    tool_result_message,
)
from gm.models import SCHEMA_VERSION, Event, GameState, Mode, Notice, Step, World
from gm.modes import tool_budget
from gm.scene import describe_scene
from gm.storage import SessionFiles, append_event, read_events
from gm.transcript import append_transcript

MAX_FORMAT_RETRIES = 2
RECENT_EXCHANGES = 3
EPILOGUE_INPUT = "(epilogue)"


@dataclass
class TurnOutcome:
    event: Event
    narration: str
    narration_source: str  # "model", "fallback" or "model_error"
    trace: list[dict[str, Any]] = field(default_factory=list)

    @property
    def notices(self) -> list[Notice]:
        return [notice for step in self.event.steps for notice in step.notices]


def fallback_narration(steps: list[Step]) -> str:
    """Plain text built from the engine's own words, used when the model fails to narrate."""
    lines = []
    for step in steps:
        lines += [n.text for n in step.notices] or [step.player.result.message]
    return " ".join(lines) if lines else "Nothing happens."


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

    # ------------------------------------------------------------ helpers

    @property
    def state(self) -> GameState:
        return self.game.state

    @property
    def ended(self) -> bool:
        return self.state.mode == Mode.ENDED

    def opening_scene(self) -> str:
        """Step 0: templated from saved state, no model call."""
        return describe_scene(self.game.observe(), resumed=self.resumed)

    def budget(self) -> int:
        return tool_budget(self.state.mode, self.max_tool_calls)

    def _recent(self) -> list[str]:
        events = [e for e in read_events(self.files.events_path) if e.player_input != EPILOGUE_INPUT]
        recent = [e for e in events[-RECENT_EXCHANGES:] if e.narration]
        return [f"Player: {e.player_input}\nGame master: {e.narration}" for e in recent]

    def _call_model(self, messages: list[dict[str, str]], sent: int, trace: list[dict[str, Any]]) -> ModelReply:
        """Call the model and record exactly what it was given (the messages added since its last call)."""
        reply = self.llm.reply(messages)
        trace.append(
            {
                "input_messages": [dict(m) for m in messages[sent:]],
                "latency_ms": reply.latency_ms,
                "prompt_tokens": reply.prompt_tokens,
                "completion_tokens": reply.completion_tokens,
                "reasoning": reply.reasoning,
                "raw": reply.text,
            }
        )
        return reply

    def _log(self, event: Event) -> None:
        append_event(event, self.files.events_path)
        append_transcript(event, self.files, self.system_prompt, self.llm.model)

    # ------------------------------------------------------------ one player message

    def run_turn(self, player_input: str) -> TurnOutcome:
        observation = self.game.observe() | {"tool_budget": self.budget()}
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": observation_message(observation, player_input, self._recent())},
        ]
        sent = 0
        steps: list[Step] = []
        trace: list[dict[str, Any]] = []
        format_errors = 0
        refusals = 0
        narration: str | None = None
        source = "model"

        try:
            while narration is None:
                reply = self._call_model(messages, sent, trace)
                messages.append({"role": "assistant", "content": reply.text})
                sent = len(messages)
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

                if len(steps) >= self.budget():
                    refusals += 1
                    trace[-1]["refused"] = f"over budget in {self.state.mode.value} mode"
                    if refusals > 1:
                        narration, source = fallback_narration(steps), "fallback"
                        break
                    messages.append({"role": "user", "content": self._limit_message()})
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

        event = self._event(player_input, observation, steps, narration, source, trace)
        self._log(event)
        return TurnOutcome(event=event, narration=narration, narration_source=source, trace=trace)

    def _limit_message(self) -> str:
        mode = self.state.mode
        if mode == Mode.COMBAT:
            why = "Combat: the player chooses every action, one per message."
        elif mode == Mode.ENDED:
            why = "The adventure has ended."
        else:
            why = f"You have used {self.max_tool_calls} tools for this message."
        narrate = f'{{"action": "{NARRATE}", "argument": {{"text": "..."}}}}'
        return f"TOOL LIMIT: {why} Do not call a tool. Reply now with {narrate}."

    def _result_payload(self, step: Step, used: int) -> dict[str, Any]:
        result = step.player.result
        observation = self.game.observe()
        budget = self.budget()
        return {
            "ok": result.ok,
            "reason": result.reason,
            "message": result.message,
            "data": result.data,
            "monsters": [
                {"actor": c.actor, "action": c.proposal.get("action"), "ok": c.result.ok, "message": c.result.message,
                 "data": c.result.data}
                for c in step.monsters
            ],
            "notices_shown_to_player": [n.text for n in step.notices],
            "mode": observation["mode"],
            "tool_calls_left": max(0, budget - used),
            "observation": observation,
        }

    def _event(
        self,
        player_input: str,
        observation: dict[str, Any],
        steps: list[Step],
        narration: str,
        source: str,
        trace: list[dict[str, Any]],
    ) -> Event:
        return Event(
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

    # ------------------------------------------------------------ the ending

    def summary(self) -> dict[str, Any]:
        """Facts for the epilogue, computed by the engine from the event log, not remembered by the model."""
        events = [e for e in read_events(self.files.events_path) if e.player_input != EPILOGUE_INPUT]
        steps = [s for e in events for s in e.steps]
        dealt = taken = hits = misses = 0
        talked_to, refused = [], 0
        for step in steps:
            if not step.player.result.ok:
                refused += 1
            action = step.player.proposal.get("action")
            data = step.player.result.data
            if step.player.result.ok and action == "attack":
                dealt += data["damage"]
                hits, misses = hits + data["hit"], misses + (not data["hit"])
            if step.player.result.ok and action == "interact" and "persona" in data:
                talked_to.append(data["target"])
            for call in step.monsters:
                if call.result.ok and call.proposal.get("action") == "attack":
                    taken += call.result.data["damage"]
        defeated = [n for n, e in self.state.entities.items() if getattr(e, "hp", 1) <= 0]
        return {
            "outcome": "victory" if self.state.player.hp > 0 else "defeat",
            "player_messages": len(events),
            "actions_taken": self.state.turn,
            "requests_refused": refused,
            "talked_to": sorted(set(talked_to)),
            "items_held": self.state.player.inventory,
            "equipped": self.state.player.equipped,
            "monsters_defeated": defeated,
            "attacks": {"hits": hits, "misses": misses, "damage_dealt": dealt},
            "damage_taken": taken,
            "health_left": f"{self.state.player.hp}/{self.state.player.max_hp}",
            "first_requests": [e.player_input for e in events[:3]],
        }

    def epilogue(self) -> TurnOutcome:
        summary = self.summary()
        messages = [
            {"role": "system", "content": EPILOGUE_PROMPT},
            {"role": "user", "content": "SUMMARY:\n" + json.dumps(summary)},
        ]
        trace: list[dict[str, Any]] = []
        source = "model"
        try:
            reply = self._call_model(messages, 0, trace)
            proposal, _ = parse_action(reply.text)
            text = proposal["argument"].get("text") if proposal and proposal["action"] == NARRATE else None
            narration = text.strip() if isinstance(text, str) and text.strip() else None
        except Exception as exc:
            trace.append({"error": f"{type(exc).__name__}: {exc}"})
            narration, source = None, "model_error"
        if narration is None:
            source = "fallback" if source == "model" else source
            won = summary["outcome"] == "victory"
            narration = (
                f"{'Victory' if won else 'Defeat'} after {summary['actions_taken']} actions. "
                f"You dealt {summary['attacks']['damage_dealt']} damage and took {summary['damage_taken']}."
            )
        event = self._event(EPILOGUE_INPUT, {"summary": summary}, [], narration, source, trace)
        self._log(event)
        return TurnOutcome(event=event, narration=narration, narration_source=source, trace=trace)

    def stored_epilogue(self) -> str | None:
        for event in reversed(read_events(self.files.events_path)):
            if event.player_input == EPILOGUE_INPUT:
                return event.narration
        return None
