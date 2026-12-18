"""The agent loop: three model roles, each with its own context, around one rules engine.

For one player message:
  1. PLANNER (tool-calling loop). Sees a compact state, the recent journal and generated tool docs.
     Each reply is one tool call, a decline, or "done". After each call it gets only what changed.
     The engine's mode sets the budget: 3 calls in exploration, 1 in combat, 0 once ended.
  2. NPC VOICE (only if the player talked to someone). Sees that NPC's persona, memory, and the
     facts the engine unlocked for the dialogue act. Its line is recorded by the engine as fact.
  3. NARRATOR. Sees lore, the scene, this turn's story beats and NPC lines to quote. Writes prose.
State is saved after every tool call; one event line and one transcript entry per message.
While a message runs, every model call, engine verdict, notice and save also goes to the live
log (live.jsonl and any listeners) the moment it happens.
"""

import datetime
import json
import re
from dataclasses import dataclass, field
from typing import Any

from gm.core.dice import Dice
from gm.core.live import AGENT, ENGINE, ERROR, MONSTER, NOTICE, SAVE, Listener, LiveLog
from gm.core.llm import LLMClient, ModelReply, split_quotes
from gm.core.storage import SessionFiles, append_event
from gm.models import (
    DECLINE,
    SCHEMA_VERSION,
    Clarification,
    DialogueAct,
    DialogueLine,
    Event,
    GameState,
    Mode,
    Notice,
    NoticeKind,
    NpcDef,
    RecentMessage,
    Step,
    World,
)
from gm.tool_engine.checks import invented_quotes
from gm.tool_engine.conditions import holds
from gm.tool_engine.engine import Game
from gm.tool_engine.plan import PlanTracker, describe, parse_entries
from gm.tool_engine.prompts import (
    CLARIFY,
    DONE,
    NARRATE,
    build_epilogue_prompt,
    build_narrator_prompt,
    build_npc_prompt,
    build_planner_prompt,
    narrator_message,
    npc_message,
    parse_action,
    parse_npc_reply,
    planner_result_message,
    planner_turn_message,
    reply_field,
)
from gm.tool_engine.scene import describe_scene
from gm.tool_engine.storage import open_session, read_events
from gm.tool_engine.tools.interact import npc_briefing
from gm.tool_engine.transcript import append_transcript, state_changes
from gm.tool_engine.views import narrator_scene, planner_view, result_payload, story_beats
from gm.tool_engine.witness import render

MAX_FORMAT_RETRIES = 2
PLANNER_JOURNAL_LINES = 6
PLANNER_RECENT_LINES = 3
RECENT_KEEP = 5
NARRATOR_JOURNAL_LINES = 6
EPILOGUE_INPUT = "(epilogue)"


@dataclass
class TurnPlan:
    """What the planner made of one message."""

    intent: str | None = None
    addressed_to: str | None = None
    refers_back_to: str | None = None
    flavour: str | None = None
    plan: list[str] = field(default_factory=list)
    tracker: PlanTracker | None = None  # None: the plan could not be checked (legacy free-text entries)
    clarify: str | None = None
    unfinished: list[str] = field(default_factory=list)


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


ATTEMPT_REASONS = {
    "item_not_in_inventory": "they had nothing of the kind left",
    "invalid_item_target": "you had nothing to sell them for it",
    "target_not_hostile": "they stopped themselves from striking you",
    "target_not_adjacent": "they were too far away",
}
GESTURE = re.compile(r"^\s*\*([^*]+)\*")
SPEECH_VERBS = "says|said|adds|added|asks|asked|replies|replied|mutters|calls|whispers"
SPEECH_TAG = re.compile(rf"^(?:\w+\s){{0,2}}(?:{SPEECH_VERBS})\b[^.!?]{{0,30}}[.!?]$")


def attempt(proposal: dict[str, Any]) -> str:
    """What a refused action looked like to the NPC it was aimed at, in plain words."""
    argument = proposal.get("argument") or {}
    action = proposal.get("action")
    if action == "use_item":
        return f"hand you their {argument.get('item', 'something')}"
    if action == "attack":
        return "attack you"
    if action == "interact":
        return "talk to you"
    return action or "do something"


def split_gesture(text: str) -> tuple[str | None, str]:
    """'*nods* Fine blade.' -> ('nods', 'Fine blade.'). Gestures are body language, never speech.

    Only a gesture that opens the reply is a gesture. Asterisks later on mark emphasis inside the words
    ("draw it *before* you go"), so they are kept as plain words."""
    gesture = None
    match = GESTURE.match(text)
    if match and match.group(1).strip():
        gesture = match.group(1).strip()
        text = text[match.end():]
    line = text.replace("*", "")
    line = " ".join(line.split()).strip().strip('"').strip()
    return gesture, line


def strip_quotes(text: str, quotes: list[str]) -> str:
    """Last resort of the dialogue guard: drop the sentences that carry invented quotes."""
    sentences = re.split(r"(?<=[.!?\u201d\"])\s+(?=[A-Z\u201c\"])", text)
    kept: list[str] = []
    dropped = False
    for sentence in sentences:
        if any(q[:40] in sentence for q in quotes):
            dropped = True
            continue
        if dropped and SPEECH_TAG.match(sentence):
            continue  # the "Odo says." left behind by a removed quote
        dropped = False
        kept.append(sentence)
    return " ".join(kept).strip()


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
        state, self.resumed = open_session(files, world)
        self.game = Game(world, state, dice)
        self.planner_prompt = build_planner_prompt(world, max_tool_calls)
        self.narrator_prompt = build_narrator_prompt(world)
        self._last_atmosphere: list[str] | None = None  # resend atmosphere only when it changes
        self._last_scene: dict[str, dict[str, Any]] | None = None  # to mark what is new or changed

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
        return describe_scene(self.game.observe(), resumed=self.resumed, intro=self.world.intro, goal=self.world.goal)

    def budget(self) -> int:
        return self._actions_left([])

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
        who = f"{label['npc']} voice ({label.get('mode', 'talk')})" if "npc" in label else role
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
            changes = [c.replace("`", "") for c in state_changes(step)] or ["no change"]
            self.live.emit(ENGINE, f"LEGAL {action}\n" + "\n".join(changes), step=number, ok=True)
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
        number = self.files.next_event_index() + 1
        self.game.state.turn = number
        self.live.start_turn(number, player_input)
        observation = self.game.observe() | {"tool_budget": self.budget()}
        steps: list[Step] = []
        dialogue: list[DialogueLine] = []
        trace: list[dict[str, Any]] = []
        plan = TurnPlan()
        narration: str | None = None
        source = "model"
        try:
            plan = self._plan(player_input, steps, trace)
            if plan.clarify:
                narration, source = plan.clarify, "clarify"
                self.state.pending_clarification = Clarification(turn=number, said=player_input, question=plan.clarify)
            else:
                self.state.pending_clarification = None
                dialogue = self._voice_npcs(steps, trace, plan)
                narration = self._narrate(player_input, steps, dialogue, trace, plan.intent, plan.flavour)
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

        self._remember(number, player_input, plan, steps, source)
        self.files.save(self.game.state)
        event = self._event(player_input, observation, steps, dialogue, narration, source, trace)
        self._log(event)
        self.live.end_turn(len(trace), len(steps), source)
        return TurnOutcome(event=event, narration=narration, narration_source=source, trace=trace)

    def _remember(self, number: int, said: str, plan: TurnPlan, steps: list[Step], source: str) -> None:
        """Keep a one-line memory of this message for the planner's RECENT MESSAGES."""
        if plan.clarify:
            outcome = f'you asked back: "{plan.clarify}"'
        elif steps:
            parts = []
            for step in steps:
                action = step.player.proposal.get("action", "?")
                result = step.player.result
                parts.append(f"{action} done" if result.ok else f"{action} refused ({result.reason})")
            outcome = "; ".join(parts)
            if plan.unfinished:
                outcome += f"; not done: {', '.join(plan.unfinished)}"
        elif source == "model_error":
            outcome = "the game master could not be reached"
        else:
            outcome = "no action; the narrator answered"
        self.state.recent = [*self.state.recent, RecentMessage(turn=number, said=said, intent=plan.intent,
                                                               outcome=outcome)][-RECENT_KEEP:]

    def _recent_lines(self) -> list[str]:
        lines = []
        for m in self.state.recent[-PLANNER_RECENT_LINES:]:
            reading = f" -> {m.intent}" if m.intent else ""
            lines.append(f'[turn {m.turn}] "{m.said}"{reading} -> {m.outcome}')
        return lines

    def _actions_left(self, steps: list[Step]) -> int:
        """Tool calls still allowed this message. A move that starts combat does not use the player's
        combat action: the round begins after it. Refused combat actions pass no time, so they do not
        use it either, but every call counts toward the per-message cap."""
        mode = self.state.mode
        if mode == Mode.ENDED:
            return 0
        cap = self.max_tool_calls - len(steps)
        if mode == Mode.COMBAT:
            used = sum(1 for s in steps if s.state_before.mode == Mode.COMBAT and (s.player.result.ok or s.monsters))
            return max(0, min(1 - used, cap))
        return max(0, cap)

    # ------------------------------------------------------------ role 1: planner

    def _plan(self, player_input: str, steps: list[Step], trace: list[dict[str, Any]]) -> TurnPlan:
        turn = TurnPlan()
        view = planner_view(self.game.observe(), self._actions_left(steps))
        pending = self.state.pending_clarification
        answers = None
        if pending is not None:
            answers = (f'(This answers your question from turn {pending.turn}, "{pending.question}", about their '
                       f'message "{pending.said}". Treat both messages together as one request.)')
        messages = [
            {"role": "system", "content": self.planner_prompt},
            {"role": "user", "content": planner_turn_message(
                player_input, view, self._journal(PLANNER_JOURNAL_LINES), self._recent_lines(),
                self._last_narration(), answers, self.state.turn)},
        ]
        sent, format_errors, refusals, off_plan = 0, 0, 0, 0
        first, rechecked, nudged_done = True, False, False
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
                    return turn
                messages.append({"role": "user", "content": f"FORMAT ERROR: {problem} Reply with one JSON object."})
                continue
            if first and not rechecked:
                problem = self._first_reply_problem(reply.text, proposal, player_input, view)
                if problem:
                    rechecked = True
                    trace[-1]["recheck"] = problem
                    self.live.emit(AGENT, f"first reply sent back once: {problem}")
                    messages.append({"role": "user", "content": f"CHECK: {problem} Reply again with one JSON object."})
                    continue
            if first:
                first = False
                intent, plan = reply_field(reply.text, "intent"), reply_field(reply.text, "plan")
                turn.intent = intent if isinstance(intent, str) else None
                entries = parse_entries(plan)
                if entries is not None:
                    turn.tracker = PlanTracker(entries)
                    turn.plan = [describe(e) for e in entries]
                else:
                    turn.plan = [str(p) for p in plan] if isinstance(plan, list) else []
                    if turn.plan:
                        self.live.emit(AGENT, "plan entries are not objects; calls will not be checked against it")
                for key in ("addressed_to", "refers_back_to", "flavour"):
                    value = reply_field(reply.text, key)
                    setattr(turn, key, value if isinstance(value, str) and value.strip() else None)
                reading = [f"{k.replace('_', ' ')}: {getattr(turn, k)}"
                           for k in ("addressed_to", "refers_back_to") if getattr(turn, k)]
                if reading:
                    self.live.emit(AGENT, "; ".join(reading), addressed_to=turn.addressed_to,
                                   refers_back_to=turn.refers_back_to)
                if turn.plan:
                    self.live.emit(AGENT, f"plan: {', '.join(turn.plan)}", plan=turn.plan)
            if proposal["action"] == CLARIFY:
                question = proposal["argument"].get("question")
                if not steps and isinstance(question, str) and question.strip():
                    turn.clarify = question.strip()
                    self.live.emit(AGENT, f'asking the player to clarify: "{turn.clarify}"')
                return turn
            if proposal["action"] in (DONE, NARRATE):
                tracker = turn.tracker
                if tracker and tracker.remaining and self._actions_left(steps) > 0 and not nudged_done:
                    # Rule 1 of CHOOSING YOUR REPLY, held in code: an entry expected to fail is still called.
                    nudged_done = True
                    left_over = ", ".join(describe(e) for e in tracker.remaining)
                    self.live.emit(AGENT, f"done with plan entries left ({left_over}); sent back once")
                    messages.append({"role": "user", "content": (
                        f"CHECK: plan entries not called yet: {left_over}. Call the next one even if you expect a "
                        "refusal (the refusal is how the world reacts), or reply done again if the player no longer "
                        "asks for it.")})
                    continue
                return turn
            kind = "entry"
            if proposal["action"] != DECLINE and turn.tracker is not None:
                accepted = turn.tracker.accepts(proposal)
                if accepted is None:
                    off_plan += 1
                    trace[-1]["off_plan"] = proposal
                    self.live.emit(AGENT, f"refused {proposal['action']}: not in the plan "
                                          f"(expected {turn.tracker.expected()})")
                    if off_plan > 1:
                        self._note_unfinished(turn, steps)
                        return turn
                    messages.append({"role": "user", "content": (
                        f"CHECK: that call is not in your plan, so it was not run. Expected "
                        f"{turn.tracker.expected()}. Do not add actions the player did not ask for; reply done if "
                        "nothing is left.")})
                    continue
                kind = accepted
            if self._actions_left(steps) <= 0:
                refusals += 1
                trace[-1]["refused"] = f"over budget in {self.state.mode.value} mode"
                self.live.emit(AGENT, f"refused {proposal['action']}: over budget in {self.state.mode.value} mode")
                if refusals > 1:
                    return turn
                messages.append({"role": "user", "content": self._limit_message()})
                continue

            if proposal["action"] == DECLINE and not proposal["argument"].get("request"):
                # The decline is valid without it; the player's own words say what could not happen.
                proposal["argument"]["request"] = player_input.strip()[:200]
            before_view = planner_view(self.game.observe(), self._actions_left(steps))
            step = self.game.act(proposal)
            self.files.save(self.game.state)
            steps.append(step)
            self._emit_step(step, len(steps))
            if turn.tracker is not None and proposal["action"] != DECLINE:
                result = step.player.result
                turn.tracker.record(kind, result.ok, result.data.get("fix"))
                if turn.tracker.fix is not None:
                    self.live.emit(AGENT, f"engine suggests a fix: move to {turn.tracker.fix['argument'].get('to')}")
            if proposal["action"] == DECLINE:
                # A decline ends the turn: the narrator explains it, so asking again only costs a call.
                self.live.emit(AGENT, "declined; planner not asked again")
                return turn
            left = self._actions_left(steps)
            after_view = planner_view(self.game.observe(), left)
            if left <= 0:
                # Nothing more is allowed this message, so asking the planner again would only cost
                # a call that must answer "done". The mode may have changed (combat started), so the
                # allowance is read again here rather than before the step.
                trace[-1]["budget_used"] = True
                self.live.emit(AGENT, "last action for this message used; planner not asked again")
                self._note_unfinished(turn, steps)
                return turn
            self.live.emit(AGENT, f"{left} action(s) left; sending the result to the planner")
            payload = result_payload(step, before_view, after_view)
            messages.append({"role": "user", "content": planner_result_message(payload)})

    @staticmethod
    def _first_reply_problem(text: str, proposal: dict[str, Any], player_input: str,
                             view: dict[str, Any]) -> str | None:
        """Checked in code, sent back at most once per turn: the reasoning fields are missing, or words the
        player spoke aloud would go undelivered although someone can hear them."""
        if proposal["action"] == CLARIFY:
            return None
        missing = [k for k in ("addressed_to", "intent", "plan") if reply_field(text, k) is None]
        if missing:
            return (f"The first reply of a turn must give {', '.join(missing)} before the action "
                    "(see HOW TO REASON).")
        if proposal["action"] not in (DONE, NARRATE, DECLINE) and not parse_entries(reply_field(text, "plan")):
            return ('"plan" must list every action you will call as objects, this one first, for example '
                    '[{"action": "move", "target": "gate"}, {"action": "interact", "target": "gate"}].')
        spoken, _ = split_quotes(player_input)
        hearers = [k["name"] for k in view.get("known", [])
                   if k.get("adjacent") and k.get("kind") in ("npc", "monster")]
        talking_to = view.get("you", {}).get("talking_to")
        if spoken and proposal["action"] in (DONE, NARRATE) and (talking_to or hearers):
            who = talking_to or hearers[0]
            return (f"The player spoke aloud {json.dumps(spoken)}. Spoken words are said to someone in the story, "
                    f"and {who} can hear them: deliver them with interact and \"say\", unless you have a reason "
                    "they are for nobody.")
        return None

    def _note_unfinished(self, turn: TurnPlan, steps: list[Step]) -> None:
        """When the allowance runs out before the plan does, say so instead of dropping it silently."""
        if turn.tracker is not None:
            remaining = [describe(e) for e in turn.tracker.remaining]
        else:
            remaining = turn.plan[len(steps):]
        if not remaining or self.state.mode == Mode.ENDED:
            return
        turn.unfinished = remaining
        if self.state.mode == Mode.COMBAT:
            why = "In combat everyone gets one action per round."
        else:
            why = f"Up to {self.max_tool_calls} actions fit in one message."
        notice = Notice(kind=NoticeKind.MODE, text=f"Not done yet: {', '.join(remaining)}. {why}")
        steps[-1].notices.append(notice)
        self.live.emit(NOTICE, notice.text, kind=notice.kind)

    def _limit_message(self) -> str:
        mode = self.state.mode
        if mode == Mode.COMBAT:
            why = "Combat: one action per round; the player chooses each one."
        elif mode == Mode.ENDED:
            why = "The adventure has ended."
        else:
            why = f"You have used all {self.max_tool_calls} actions for this message."
        return f'LIMIT: {why} Reply {{"action": "{DONE}"}}.'

    # ------------------------------------------------------------ role 2: NPC voice

    def _voice_npcs(self, steps: list[Step], trace: list[dict[str, Any]], plan: TurnPlan) -> list[DialogueLine]:
        """One reply per NPC involved this turn. "talk": the player spoke to them (the last conversation
        counts). "react": the player did something to them (a trade, a refused attempt) without
        speaking; the NPC may answer with a gesture, words or both."""
        talks: dict[str, Step] = {}
        did: dict[str, list[str]] = {}
        for step in steps:
            target = step.player.proposal.get("argument", {}).get("target")
            if not isinstance(target, str) or not isinstance(self.world.entities.get(target), NpcDef):
                continue
            result = step.player.result
            if result.ok and "briefing" in result.data:
                talks[target] = step
                continue
            if result.ok:
                did.setdefault(target, []).extend(render(self.world, e, target) for e in step.events)
            else:
                why = ATTEMPT_REASONS.get(result.reason or "", "it did not happen")
                did.setdefault(target, []).append(f"The traveler tried to {attempt(step.player.proposal)}, but {why}.")

        lines = []
        for npc in [*talks, *(n for n in did if n not in talks)]:
            definition = self.world.entities[npc]
            assert isinstance(definition, NpcDef)
            reacting = npc not in talks
            data = talks[npc].player.result.data if not reacting else {}
            # Recompute with the current state: later actions this turn (a trade) may have changed the facts.
            briefing = npc_briefing(self.world, self.state, npc, data.get("dialogue"), data.get("about"))
            if reacting:
                briefing = briefing | {"facts_to_share": [], "may_bring_up": [], "fact_ids": []}
            step = talks.get(npc)
            seen = render(self.world, step.events[0], npc) if step and step.events else "The traveler approaches you."
            messages = [
                {"role": "system", "content": build_npc_prompt(definition.display_name, definition.persona)},
                {"role": "user", "content": npc_message(briefing, data.get("player_said"), seen, did.get(npc),
                                                        reacting)},
            ]
            reply = self._call("npc", messages, 0, trace, npc=npc, mode="react" if reacting else "talk")
            # JSON keeps body language and speech apart; an old-style "*nods* words" reply still works.
            parsed = parse_npc_reply(reply.text)
            gesture, line = parsed if parsed is not None else split_gesture(reply.text)
            if not line and not gesture:
                continue
            if line:
                self.game.record_speech(npc, line, briefing["fact_ids"])
                self.files.save(self.game.state)
                facts = ", ".join(briefing["fact_ids"]) or "none"
                self.live.emit(AGENT, f"{definition.display_name}'s line recorded as fact (facts shared: {facts})")
                self.live.emit(SAVE, "state.json saved")
            if gesture:
                self.live.emit(AGENT, f"{definition.display_name} reacts: *{gesture}*")
            lines.append(DialogueLine(npc=npc, line=line, gesture=gesture, mode="react" if reacting else "talk",
                                      dialogue=data.get("dialogue"), about=data.get("about"),
                                      facts_given=briefing["fact_ids"]))
        return lines

    # ------------------------------------------------------------ role 3: narrator

    def _narrate(self, player_input: str, steps: list[Step], dialogue: list[DialogueLine],
                 trace: list[dict[str, Any]], intent: str | None = None,
                 flavour: str | None = None) -> str | None:
        observation = self.game.observe()
        atmosphere = observation.get("atmosphere", [])
        include_atmosphere = atmosphere != self._last_atmosphere
        self._last_atmosphere = atmosphere
        scene = narrator_scene(self.world, observation, include_atmosphere, self._last_scene)
        self._last_scene = {e["name"]: e for e in observation.get("nearby", [])}
        npc_lines = []
        for d in dialogue:
            entry = {"who": self.world.display_name(d.npc), "line": d.line}
            npc_lines.append(entry | {"gesture": d.gesture} if d.gesture else entry)
        shown_intent = intent if intent and intent.startswith("question") else None
        if shown_intent:
            shown_intent = f"{shown_intent} (a question for the game master)"
        messages = [
            {"role": "system", "content": self.narrator_prompt},
            {"role": "user", "content": narrator_message(
                player_input, story_beats(self.world, steps), npc_lines, scene,
                self._journal(NARRATOR_JOURNAL_LINES), self._last_narration(), shown_intent, flavour)},
        ]
        said = [player_input] + [d.line for d in dialogue if d.line]
        reply = self._call("narrator", messages, 0, trace)
        text = reply.text.strip()
        invented = invented_quotes(text, said)
        if text and invented:
            # Dialogue guard: words in quotes must have been said. Ask once for a rewrite, then cut.
            trace[-1]["invented_quotes"] = invented
            self.live.emit(AGENT, f"narration quotes words nobody said ({len(invented)}); asking for a rewrite")
            messages += [
                {"role": "assistant", "content": text},
                {"role": "user", "content": "CHECK FAILED: these quoted words were never said: "
                 + json.dumps(invented) + ". Rewrite the narration without them. Only PLAYER SAID and NPC SPOKE "
                 "may be quoted; show any other reaction as body language. Reply with the narration only."},
            ]
            retry = self._call("narrator", messages, len(messages) - 1, trace, retry="invented quotes")
            text = retry.text.strip() or text
            still = invented_quotes(text, said)
            if still:
                text = strip_quotes(text, still)
                trace[-1]["stripped_quotes"] = still
                self.live.emit(AGENT, f"rewrite still invented {len(still)} quote(s); removed those sentences")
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
                skip = {DialogueAct.GREET, DialogueAct.ASK_FOR_HELP}  # introductions and advice are not feelings
                feelings[definition.display_name] = [
                    f.text for f in definition.facts
                    if not skip & set(f.acts) and holds(self.state, f.when, npc=name)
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
        self.live.start_turn(self.files.next_event_index() + 1, EPILOGUE_INPUT)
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
                f"{'Victory' if won else 'Defeat'} after {self.state.turn} messages. "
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

