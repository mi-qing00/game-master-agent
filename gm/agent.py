"""The agent loop: three model roles, each with its own context, around one rules engine.

For one player message:
  1. PLANNER (tool-calling loop). Sees a compact state, the recent journal and generated tool docs.
     Each reply is one tool call, a decline, or "done". After each call it gets only what changed.
     The engine's mode sets the budget: 3 calls in exploration, 1 in combat, 0 once ended.
  2. NPC VOICE (only if the player talked to someone). Sees that NPC's persona, memory, and the
     facts unlocked by the topic asked about. Its line is recorded by the engine as fact.
  3. NARRATOR. Sees lore, the scene, this turn's story beats and NPC lines to quote. Writes prose.
State is saved after every tool call; one event line and one transcript entry per message.
While a message runs, every model call, engine verdict, notice and save also goes to the live
log (live.jsonl and any listeners) the moment it happens.
"""

import datetime
import json
from dataclasses import dataclass, field
from typing import Any

from gm.conditions import holds
from gm.dice import Dice
from gm.engine import Game
from gm.live import AGENT, ENGINE, ERROR, MONSTER, NOTICE, SAVE, Listener, LiveLog
from gm.llm import (
    DONE,
    NARRATE,
    LLMClient,
    ModelReply,
    build_epilogue_prompt,
    build_narrator_prompt,
    build_npc_prompt,
    build_planner_prompt,
    narrator_message,
    npc_message,
    parse_action,
    planner_result_message,
    planner_turn_message,
)
from gm.models import SCHEMA_VERSION, DialogueLine, Event, GameState, Mode, Notice, NpcDef, Step, World
from gm.modes import tool_budget
from gm.scene import describe_scene
from gm.storage import SessionFiles, append_event, read_events
from gm.tools.interact import npc_briefing
from gm.transcript import append_transcript, state_changes
from gm.views import narrator_scene, planner_view, result_payload, story_beats
from gm.witness import render

MAX_FORMAT_RETRIES = 2
PLANNER_JOURNAL_LINES = 6
NARRATOR_JOURNAL_LINES = 6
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


def fallback_narration(steps: list[Step], dialogue: list[DialogueLine], world: World) -> str:
    """Plain text from the engine's own words and recorded NPC lines, used when the narrator fails."""
    lines = []
    for step in steps:
        lines += [n.text for n in step.notices] or [step.player.result.message]
    lines += [f'{world.display_name(d.npc)}: "{d.line}"' for d in dialogue]
    return " ".join(lines) if lines else "Nothing happens."


def _reply_summary(role: str, text: str) -> str:
    """A one-line version of a model reply for the live log."""
    if role == "planner":
        proposal, problem = parse_action(text)
        if proposal is None:
            return f"unreadable: {problem}"
        try:
            intent = json.loads(text).get("intent")
        except (json.JSONDecodeError, AttributeError):
            intent = None
        argument = json.dumps(proposal.get("argument", {}), ensure_ascii=False)
        shown = proposal["action"] if proposal["action"] in (DONE, NARRATE) else f"{proposal['action']} {argument}"
        return f"-> {shown}" + (f"  ({intent})" if intent else "")
    flat = " ".join(text.split())
    if role == "npc":
        return f'says "{flat[:90]}{"..." if len(flat) > 90 else ""}"'
    return f"wrote {len(flat)} characters"


class Agent:
    def __init__(
        self,
        world: World,
        files: SessionFiles,
        llm: LLMClient,
        dice: Dice | None = None,
        max_tool_calls: int = 3,
        listeners: list[Listener] | None = None,
    ) -> None:
        self.world = world
        self.files = files
        self.llm = llm
        self.live = LiveLog(files.live_path, listeners)
        self.max_tool_calls = max_tool_calls
        state, self.resumed = files.open(world)
        self.game = Game(world, state, dice)
        self.planner_prompt = build_planner_prompt(world, max_tool_calls)
        self.narrator_prompt = build_narrator_prompt(world)
        self._last_atmosphere: list[str] | None = None  # resend atmosphere only when it changes

    # ------------------------------------------------------------ helpers

    @property
    def state(self) -> GameState:
        return self.game.state

    @property
    def ended(self) -> bool:
        return self.state.mode == Mode.ENDED

    @property
    def system_prompt(self) -> str:
        """The prompts shown once at the top of the transcript."""
        return f"=== PLANNER ===\n{self.planner_prompt}\n\n=== NARRATOR ===\n{self.narrator_prompt}"

    def opening_scene(self) -> str:
        """Step 0: templated from saved state, no model call."""
        return describe_scene(self.game.observe(), resumed=self.resumed)

    def budget(self) -> int:
        return tool_budget(self.state.mode, self.max_tool_calls)

    def _journal(self, lines: int) -> list[str]:
        return [f"[turn {e.turn}] {e.text}" for e in self.state.journal[-lines:]]

    def _last_narration(self) -> str | None:
        for event in reversed(read_events(self.files.events_path)):
            if event.player_input != EPILOGUE_INPUT and event.narration:
                return event.narration
        return None

    def _call(self, role: str, messages: list[dict[str, str]], sent: int, trace: list[dict[str, Any]],
              **label: Any) -> ModelReply:
        """Call the model for one role and record exactly what it was given."""
        who = f"{label['npc']} voice" if "npc" in label else role
        self.live.emit(role, f"asking the {who} model", messages_sent=len(messages) - sent)
        reply = self.llm.reply(messages, role=role)
        self.live.emit(role, f"{_reply_summary(role, reply.text)}  [{reply.latency_ms} ms]",
                       latency_ms=reply.latency_ms, raw=reply.text, **reply.extra)
        trace.append(
            {
                "role": role,
                **label,
                "input_messages": [dict(m) for m in messages[sent:]],
                "latency_ms": reply.latency_ms,
                "prompt_tokens": reply.prompt_tokens,
                "completion_tokens": reply.completion_tokens,
                "reasoning": reply.reasoning,
                "raw": reply.text,
                **reply.extra,
            }
        )
        return reply

    def _emit_step(self, step: Step, number: int) -> None:
        result = step.player.result
        action = step.player.proposal.get("action", "?")
        if result.ok:
            changes = "; ".join(c.replace("`", "") for c in state_changes(step)) or "no change"
            self.live.emit(ENGINE, f"LEGAL {action}: {changes}", step=number, ok=True)
        else:
            self.live.emit(ENGINE, f"REFUSED {action} ({result.reason}): {result.message}; state unchanged",
                           step=number, ok=False, reason=result.reason)
        for monster in step.monsters:
            self.live.emit(MONSTER, f"{monster.actor}: {monster.result.message}", step=number)
        for notice in step.notices:
            self.live.emit(NOTICE, notice.text, kind=notice.kind)
        self.live.emit(SAVE, f"state.json saved (step {number})")

    def _log(self, event: Event) -> None:
        append_event(event, self.files.events_path)
        append_transcript(event, self.files, self.system_prompt, self.llm.model)

    # ------------------------------------------------------------ one player message

    def run_turn(self, player_input: str) -> TurnOutcome:
        self.live.start_turn(self.files.next_event_index(), player_input)
        observation = self.game.observe() | {"tool_budget": self.budget()}
        steps: list[Step] = []
        dialogue: list[DialogueLine] = []
        trace: list[dict[str, Any]] = []
        narration: str | None = None
        source = "model"
        try:
            self._plan(player_input, steps, trace)
            dialogue = self._voice_npcs(steps, trace)
            narration = self._narrate(player_input, steps, dialogue, trace)
            if narration is None:
                narration, source = fallback_narration(steps, dialogue, self.world), "fallback"
        except Exception as exc:  # network failure, rate limit after retries, bad key...
            narration = (
                f"(The game master could not reach the model: {type(exc).__name__}. "
                "Your progress is saved.) " + fallback_narration(steps, dialogue, self.world)
            ).strip()
            source = "model_error"
            trace.append({"role": "error", "error": f"{type(exc).__name__}: {exc}"})
            self.live.emit(ERROR, f"{type(exc).__name__}: {exc}; using the engine's own words")

        event = self._event(player_input, observation, steps, dialogue, narration, source, trace)
        self._log(event)
        self.live.end_turn(len(trace), len(steps), source)
        return TurnOutcome(event=event, narration=narration, narration_source=source, trace=trace)

    # ------------------------------------------------------------ role 1: planner

    def _plan(self, player_input: str, steps: list[Step], trace: list[dict[str, Any]]) -> None:
        view = planner_view(self.game.observe(), self.budget())
        messages = [
            {"role": "system", "content": self.planner_prompt},
            {"role": "user", "content": planner_turn_message(player_input, view, self._journal(PLANNER_JOURNAL_LINES))},
        ]
        sent, format_errors, refusals = 0, 0, 0
        while True:
            reply = self._call("planner", messages, sent, trace)
            messages.append({"role": "assistant", "content": reply.text})
            sent = len(messages)
            proposal, problem = parse_action(reply.text)

            if proposal is None:
                format_errors += 1
                trace[-1]["format_error"] = problem
                then = "asking again" if format_errors <= MAX_FORMAT_RETRIES else "giving up on tools this turn"
                self.live.emit(AGENT, f"unreadable reply ({problem}); {then}")
                if format_errors > MAX_FORMAT_RETRIES:
                    return
                messages.append({"role": "user", "content": f"FORMAT ERROR: {problem} Reply with one JSON object."})
                continue
            if proposal["action"] in (DONE, NARRATE):
                return
            if len(steps) >= self.budget():
                refusals += 1
                trace[-1]["refused"] = f"over budget in {self.state.mode.value} mode"
                self.live.emit(AGENT, f"refused {proposal['action']}: over budget in {self.state.mode.value} mode")
                if refusals > 1:
                    return
                messages.append({"role": "user", "content": self._limit_message()})
                continue

            before_view = planner_view(self.game.observe(), self.budget() - len(steps))
            step = self.game.act(proposal)
            self.files.save(self.game.state)
            steps.append(step)
            self._emit_step(step, len(steps))
            after_view = planner_view(self.game.observe(), max(0, self.budget() - len(steps)))
            if len(steps) >= self.budget():
                # Nothing more is allowed this message, so asking the planner again would only cost
                # a call that must answer "done". The mode may have changed (combat started), so the
                # budget is read again here rather than before the step.
                trace[-1]["budget_used"] = True
                self.live.emit(AGENT, "last action for this message used; planner not asked again")
                return
            self.live.emit(AGENT, f"{self.budget() - len(steps)} action(s) left; sending the result to the planner")
            payload = result_payload(step, before_view, after_view)
            messages.append({"role": "user", "content": planner_result_message(payload)})

    def _limit_message(self) -> str:
        mode = self.state.mode
        if mode == Mode.COMBAT:
            why = "Combat: the player chooses every action, one per message."
        elif mode == Mode.ENDED:
            why = "The adventure has ended."
        else:
            why = f"You have used all {self.max_tool_calls} actions for this message."
        return f'LIMIT: {why} Reply {{"action": "{DONE}"}}.'

    # ------------------------------------------------------------ role 2: NPC voice

    def _voice_npcs(self, steps: list[Step], trace: list[dict[str, Any]]) -> list[DialogueLine]:
        """One reply per NPC the player talked to this turn (the last conversation with each)."""
        talks: dict[str, Step] = {}
        for step in steps:
            data = step.player.result.data
            if step.player.result.ok and "briefing" in data:
                talks[data["target"]] = step
        lines = []
        for npc, step in talks.items():
            definition = self.world.entities[npc]
            assert isinstance(definition, NpcDef)
            data = step.player.result.data
            # Recompute with the current state: later actions this turn (a trade) may have changed the facts.
            briefing = npc_briefing(self.world, self.state, npc, data.get("topic"))
            seen = render(self.world, step.events[0], npc) if step.events else "The traveler approaches you."
            messages = [
                {"role": "system", "content": build_npc_prompt(definition.display_name, definition.persona)},
                {"role": "user", "content": npc_message(briefing, data.get("player_said"), seen)},
            ]
            reply = self._call("npc", messages, 0, trace, npc=npc)
            line = reply.text.strip().strip('"').strip()
            if not line:
                continue
            self.game.record_speech(npc, line, briefing["fact_ids"])
            self.files.save(self.game.state)
            facts = ", ".join(briefing["fact_ids"]) or "none"
            self.live.emit(AGENT, f"{definition.display_name}'s line recorded as fact (facts shared: {facts})")
            self.live.emit(SAVE, "state.json saved")
            lines.append(DialogueLine(npc=npc, line=line, topic=data.get("topic"), facts_given=briefing["fact_ids"]))
        return lines

    # ------------------------------------------------------------ role 3: narrator

    def _narrate(self, player_input: str, steps: list[Step], dialogue: list[DialogueLine],
                 trace: list[dict[str, Any]]) -> str | None:
        observation = self.game.observe()
        atmosphere = observation.get("atmosphere", [])
        include_atmosphere = atmosphere != self._last_atmosphere
        self._last_atmosphere = atmosphere
        scene = narrator_scene(self.world, observation, include_atmosphere)
        npc_lines = [{"who": self.world.display_name(d.npc), "line": d.line} for d in dialogue]
        messages = [
            {"role": "system", "content": self.narrator_prompt},
            {"role": "user", "content": narrator_message(
                player_input, story_beats(self.world, steps), npc_lines, scene,
                self._journal(NARRATOR_JOURNAL_LINES), self._last_narration())},
        ]
        reply = self._call("narrator", messages, 0, trace)
        text = reply.text.strip()
        return text or None

    # ------------------------------------------------------------ logging

    def _event(self, player_input: str, observation: dict[str, Any], steps: list[Step],
               dialogue: list[DialogueLine], narration: str, source: str, trace: list[dict[str, Any]]) -> Event:
        return Event(
            schema_version=SCHEMA_VERSION,
            session_id=self.files.session_id,
            index=self.files.next_event_index(),
            timestamp=datetime.datetime.now(datetime.UTC).isoformat(),
            player_input=player_input,
            observation=observation,
            steps=steps,
            dialogue=dialogue,
            narration=narration,
            trace={"model": self.llm.model, "narration_source": source, "calls": trace},
        )

    # ------------------------------------------------------------ the ending

    def summary(self) -> dict[str, Any]:
        """Facts for the epilogue, from the engine's journal and log, never from model memory."""
        events = [e for e in read_events(self.files.events_path) if e.player_input != EPILOGUE_INPUT]
        steps = [s for e in events for s in e.steps]
        dealt = taken = hits = misses = refused = 0
        for step in steps:
            if not step.player.result.ok:
                refused += 1
            data = step.player.result.data
            if step.player.result.ok and step.player.proposal.get("action") == "attack":
                dealt += data["damage"]
                hits, misses = hits + data["hit"], misses + (not data["hit"])
            for call in step.monsters:
                if call.result.ok and call.proposal.get("action") == "attack":
                    taken += call.result.data["damage"]
        feelings = {}
        for name, definition in self.world.entities.items():
            if isinstance(definition, NpcDef) and any(m.kind == "said" for m in self.state.entities[name].memory):
                feelings[definition.display_name] = [
                    f.text for f in definition.facts if f.topic != "greeting" and holds(self.state, f.when, npc=name)
                ]
        return {
            "outcome": "victory" if self.state.player.hp > 0 else "defeat",
            "health_left": f"{self.state.player.hp}/{self.state.player.max_hp}",
            "player_messages": len(events),
            "requests_refused": refused,
            "attacks": {"hits": hits, "misses": misses, "damage_dealt": dealt},
            "damage_taken": taken,
            "people_met_now_feel": feelings,
        }

    def epilogue(self) -> TurnOutcome:
        self.live.start_turn(self.files.next_event_index(), EPILOGUE_INPUT)
        summary = self.summary()
        journal = [f"[turn {e.turn}] {e.text}" for e in self.state.journal]
        user = "OUTCOME:\n" + json.dumps(summary) + "\n\nJOURNAL:\n" + "\n".join(journal)
        messages = [{"role": "system", "content": build_epilogue_prompt(self.world)}, {"role": "user", "content": user}]
        trace: list[dict[str, Any]] = []
        source = "model"
        narration: str | None = None
        try:
            narration = self._call("epilogue", messages, 0, trace).text.strip() or None
        except Exception as exc:
            trace.append({"role": "error", "error": f"{type(exc).__name__}: {exc}"})
            source = "model_error"
            self.live.emit(ERROR, f"{type(exc).__name__}: {exc}; using the template epilogue")
        if narration is None:
            source = "fallback" if source == "model" else source
            won = summary["outcome"] == "victory"
            narration = (
                f"{'Victory' if won else 'Defeat'} after {self.state.turn} actions. "
                f"You dealt {summary['attacks']['damage_dealt']} damage and took {summary['damage_taken']}."
            )
        event = self._event(EPILOGUE_INPUT, {"summary": summary, "journal": journal}, [], [], narration, source, trace)
        self._log(event)
        self.live.end_turn(len(trace), 0, source)
        return TurnOutcome(event=event, narration=narration, narration_source=source, trace=trace)

    def stored_epilogue(self) -> str | None:
        for event in reversed(read_events(self.files.events_path)):
            if event.player_input == EPILOGUE_INPUT:
                return event.narration
        return None

