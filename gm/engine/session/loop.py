"""The agent loop of a social world: one player message = one round (brief C4, C7).

    player text
      -> INTERPRETER  closed lists (menu, handles, held facts, accusations): one move + one command,
                      facts, persuade, manner
      -> ENGINE       requirements -> effects -> perception -> detectors -> scores -> rules
      -> QUEUE        addressed, reactions, routines; once per NPC per round; call budget
           -> NPC calls  parallel; card + state + beliefs + attitude labels; one command from its
                         menu, its line, manner, believe/doubt, judgment categories
           -> ENGINE     applies each NPC result in queue order (a new listener joins the next wave)
      -> WITNESSES    one batched judgment call for everyone who saw something but got no turn
      -> SCHEDULES / RULES / ENDINGS / STATUS TICKS / INVARIANTS
      -> NARRATOR     one call: beats + quoted lines; never a hidden truth
      -> SAVE (atomic) and LOG (live.jsonl as it happens; events.jsonl and transcript.md per round)

Every model call goes through gm.agents.harness.call_model; a failed call falls back to the role's safe
default (interpreter: clarify; NPC: no action; narrator: plain system lines).
"""

import datetime
import time
from dataclasses import dataclass, field
from typing import Any

from gm.agents.harness import CALL_TIMEOUT_S, CallRecord, RecordedClient, call_model, parallel
from gm.agents.usage import Usage
from gm.core.dice import Dice
from gm.core.live import Listener, LiveLog
from gm.core.storage import save_state
from gm.engine.models.protocol import InterpreterReply, NpcReply, WitnessReply
from gm.engine.models.world import ChronicleEvent, QueuedTurn, SocialEvent, SocialState, SocialWorld
from gm.engine.prompts.interpreter import INTERPRETER_VERSION, check_interpreter, interpreter_system, interpreter_user
from gm.engine.prompts.narrator import NARRATOR_VERSION, RoundPassage, as_text, narrator_system, narrator_user
from gm.engine.prompts.npc import (
    NPC_VERSION,
    WITNESS_VERSION,
    check_npc,
    check_witness,
    npc_system,
    npc_user,
    witness_system,
    witness_user,
)
from gm.engine.rules.chronicle import NARRATOR_VIEW, ChronicleView, render
from gm.engine.rules.grid import area_of
from gm.engine.rules.round import Round
from gm.engine.rules.steps import (
    aims_due,
    apply_npc_turn,
    apply_verdicts,
    end_round,
    invariants,
    order_queue,
    player_action,
    run_schedules,
    took_turn,
    witnesses_due,
)
from gm.engine.session.log import append_social_transcript, format_engine_record
from gm.engine.session.output import RoundView, round_view

RECENT_KEEP = 5
# Design review 3A: when the interpreter call fails, say so honestly; the player did nothing wrong, and a
# clarify passes no time, so she can simply try again.
CLARIFY_DEFAULT = InterpreterReply(kind="clarify", question="I lost the thread there; nothing happened. Try again.")


@dataclass
class RoundOutcome:
    event: SocialEvent
    narration: str
    notices: list[dict[str, str]]
    ended: bool
    calls: list[CallRecord] = field(default_factory=list)
    source: str = "model"  # model | fallback | clarify | decline: a front end shows clarify and decline as the GM
    passage: list[tuple[str, Any]] = field(default_factory=list)  # ("prose", text) | ("line", (who, what)), in order

    @property
    def prose(self) -> str:
        """The narration alone, without the dialogue."""
        return " ".join(v for k, v in self.passage if k == "prose")

    @property
    def spoken(self) -> list[tuple[str, str]]:
        """(who, what), word for word (D25), in the order spoken."""
        return [v for k, v in self.passage if k == "line"]

    @property
    def time_passed(self) -> bool:
        return self.event.time_passed

    @property
    def view(self) -> RoundView:
        """What a front end shows the player (D63)."""
        return round_view(self.event.round, self.source, self.passage, self.notices, self.event.state_after.ending)


class SocialLoop:
    """One session of a social world. `files` may be None for tests and replays (nothing is written)."""

    def __init__(self, world: SocialWorld, state: SocialState, llm: Any, *, dice: Dice | None = None,
                 files: Any = None, listeners: list[Listener] | None = None,
                 timeout_s: float = CALL_TIMEOUT_S) -> None:
        self.world = world
        self.state = state
        self.llm = llm
        self.dice = dice or Dice()
        self.files = files
        self.timeout_s = timeout_s
        self.live = LiveLog(files.live_path if files is not None else None, listeners)
        self.usage = Usage()

    # ------------------------------------------------------------------ public

    @property
    def ended(self) -> bool:
        return self.state.ending is not None

    def run_round(self, player_input: str) -> RoundOutcome:
        started = time.perf_counter()
        before = self.state.model_copy(deep=True)
        work = self.state.model_copy(deep=True)
        rnd = Round(world=self.world, state=work, dice=self.dice, number=work.round + 1, sink=self._sink)
        self.live.start_turn(rnd.number, player_input)
        calls: list[CallRecord] = []
        self.live.emit("turn", self._header(rnd))

        check = check_interpreter(rnd)
        reading, record = call_model(
            self.llm, key=f"r{rnd.number}:interpreter:player", role="planner", actor="player", why="read message",
            version=INTERPRETER_VERSION, system=interpreter_system(rnd), user=interpreter_user(rnd, player_input),
            schema=InterpreterReply, default=CLARIFY_DEFAULT, check=check,
            timeout_s=self.timeout_s, on_attempt=self._attempt)
        self._call(calls, record)
        unread = check.player_reason if record.outcome == "default" else None
        rnd.log("interpreter", reading=reading.kind, move=reading.move, command=reading.command, params=reading.params,
                facts=[f.model_dump() for f in reading.facts], persuade=reading.persuade, manner=str(reading.manner),
                **({"lines": [_logged(line) for line in reading.lines]} if reading.lines else {}))

        queue_info: dict[str, Any] = {}
        time_passed = self._passes_time(reading)
        if time_passed and self.state.ending is None:
            work.round = rnd.number
            outcomes = player_action(rnd, reading)
            if outcomes and not any(o.ok for o in outcomes) and reading.kind == "act":
                time_passed = False  # D12: a fully refused message changes nothing and passes no time
                rnd = self._rewind(rnd, before)
            else:
                queue_info = self._npc_phase(rnd, calls)
                run_schedules(rnd)
                end_round(rnd)
        if not time_passed:
            rnd.state = before.model_copy(deep=True) if rnd.state is work else rnd.state
        problems = invariants(self.world, rnd.state, rnd, queue_info.get("acted"))
        for problem in problems:
            rnd.log("invariant_failed", problem=problem)

        narration, source, passage = self._narrate(rnd, player_input, reading, calls, time_passed, unread)
        self._remember(rnd, player_input, reading, time_passed)
        new_events = list(rnd.chronicle.pending) if time_passed else []
        if time_passed:
            rnd.chronicle.commit()
        self.state = rnd.state
        timings = {"total_ms": int((time.perf_counter() - started) * 1000),
                   "calls": {c.key: c.latency_ms for c in calls}}
        event = SocialEvent(
            schema_version=1, session_id=self.state.session_id,
            index=self.files.next_event_index() if self.files else 0,
            timestamp=datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
            player_input=player_input, round=rnd.number, time_passed=time_passed,
            reading=reading.model_dump(mode="json"), calls=[c.as_dict() for c in calls], dice=list(rnd.rolls),
            records=rnd.records, notices=rnd.notices, lines=rnd.lines, queue=queue_info, invariants=problems,
            narration=narration, narration_source=source, timings=timings,
            state_before=before, state_after=self.state.model_copy(deep=True))
        self._save(event, new_events)
        self.usage.add_all(calls)
        self.live.end_turn(len(calls), len(rnd.lines), source)
        return RoundOutcome(event=event, narration=narration, notices=rnd.notices, ended=self.ended, calls=calls,
                            source=source, passage=passage)

    # ------------------------------------------------------------------ phases

    @staticmethod
    def _passes_time(reading: InterpreterReply) -> bool:
        if reading.kind == "act":
            return True
        return reading.kind == "decline" and reading.manner.value != "calm"

    def _rewind(self, rnd: Round, before: SocialState) -> Round:
        """Keep the refusal notices and log; drop any state change (there should be none)."""
        rnd.state = before.model_copy(deep=True)
        return rnd

    def _npc_phase(self, rnd: Round, calls: list[CallRecord]) -> dict[str, Any]:
        """Queue waves: addressed, reactions, then aims; once per NPC; within the call budget (C4)."""
        world, state = self.world, rnd.state
        budget = world.rules.npc_calls_per_round
        pending: list[QueuedTurn] = list(rnd.queue)
        rnd.queue = []
        aims = aims_due(rnd)
        acted: list[str] = []
        dropped: list[dict[str, str]] = []
        used = 0
        while state.ending is None:
            entries = [e for e in order_queue(world, pending + aims)
                       if e.npc not in acted and state.characters[e.npc].alive]
            if not entries:
                break
            wave = entries[:max(0, budget - used)]
            # D44: a turn past the budget is dropped, not carried: next round the NPC sees what it missed in
            # its view of the chronicle, but answers what is in front of it then, not a stale reason.
            for entry in entries[len(wave):]:
                dropped.append({"npc": entry.npc, "why": entry.why, "reason": "budget"})
            if not wave:
                break
            rnd.log("queue", wave=[f"{e.npc} ({e.why})" for e in wave])
            # Who addressed each NPC is fixed when its call is built, so the reply check and the engine
            # agree on whom its words go to even after earlier replies in this wave add lines (review T3).
            addressed = [self._addressed_by(rnd, entry) for entry in wave]
            jobs = [self._npc_job(rnd, entry, by) for entry, by in zip(wave, addressed, strict=True)]
            for entry in wave:
                rnd.witnesses.discard(entry.npc)
            results = parallel(jobs)
            used += len(wave)
            pending = []
            for entry, by, (reply, record) in zip(wave, addressed, results, strict=True):
                self._call(calls, record)
                acted.append(entry.npc)
                took_turn(rnd, entry)
                apply_npc_turn(rnd, entry.npc, reply, by)
                for new in rnd.queue:
                    if new.npc in acted:
                        dropped.append({"npc": new.npc, "why": new.why, "reason": "already acted"})
                    else:
                        pending.append(new)
                rnd.queue = []
            aims = [a for a in aims if a.npc not in acted]
        witnessed = self._witnesses(rnd, calls, acted)
        info = {"acted": acted, "dropped": dropped, "calls": used, "witness_calls": witnessed}
        rnd.log("queue_done", **info)
        return info

    def _addressed_by(self, rnd: Round, entry: QueuedTurn) -> str | None:
        if entry.why not in ("addressed", "reaction"):
            return None
        for line in reversed(rnd.lines):
            if entry.npc in line["listeners"]:
                return line["speaker"]
        for line in reversed(rnd.lines):
            if entry.npc != line["speaker"] and area_of(self.world, rnd.state, line["speaker"]) == area_of(
                    self.world, rnd.state, entry.npc):
                return line["speaker"]
        return None

    def _npc_job(self, rnd: Round, entry: QueuedTurn, addressed_by: str | None):
        system, user = npc_system(rnd, entry.npc), npc_user(rnd, entry.npc, entry.why, entry.detail, addressed_by)
        check = check_npc(rnd, entry.npc, addressed_by)
        key = f"r{rnd.number}:npc:{entry.npc}"

        def job() -> tuple[NpcReply, CallRecord]:
            return call_model(self.llm, key=key, role="npc", actor=entry.npc, why=f"{entry.why}: {entry.detail}",
                              version=NPC_VERSION, system=system, user=user, schema=NpcReply, default=NpcReply(),
                              check=check, timeout_s=self.timeout_s, on_attempt=self._attempt)
        return job

    def _witnesses(self, rnd: Round, calls: list[CallRecord], acted: list[str]) -> int:
        """One call per character who perceived something but took no turn (D54), each in its own context, in
        parallel, within their own budget. Past it, claims stay pending for the character's next call."""
        due = witnesses_due(rnd, acted)
        budget = self.world.rules.witness_calls_per_round
        who, skipped = due[:budget], due[budget:]
        if skipped:
            rnd.log("queue", skipped_witnesses=skipped, reason="witness budget")
        if not who:
            return 0
        rnd.log("queue", witnesses=who)
        results = parallel([self._witness_job(rnd, npc) for npc in who])
        for npc, (reply, record) in zip(who, results, strict=True):
            self._call(calls, record)
            apply_verdicts(rnd, npc, reply.beliefs, reply.judgments)
        return len(who)

    def _witness_job(self, rnd: Round, npc: str):
        system, user, check = witness_system(rnd, npc), witness_user(rnd, npc), check_witness(rnd, npc)
        key = f"r{rnd.number}:witness:{npc}"

        def job() -> tuple[WitnessReply, CallRecord]:
            return call_model(self.llm, key=key, role="npc", actor=npc, why="witness: judges what it perceived",
                              version=WITNESS_VERSION, system=system, user=user, schema=WitnessReply,
                              default=WitnessReply(), check=check, timeout_s=self.timeout_s,
                              on_attempt=self._attempt)
        return job

    def _narrate(self, rnd: Round, player_input: str, reading: InterpreterReply, calls: list[CallRecord],
                 time_passed: bool, unread: str | None) -> tuple[str, str, list[tuple[str, Any]]]:
        """(narration as text, source, the passage as printable parts in order). `unread`: why a reading that
        was refused twice was refused, in the player's words."""
        if unread:
            text = f"Nothing happened: {unread.rstrip('.')}."
            return text, "clarify", [("prose", text)]
        if reading.kind == "clarify":
            text = reading.question or CLARIFY_DEFAULT.question or ""
            return text, "clarify", [("prose", text)]
        if reading.kind == "decline" and not time_passed:
            text = f"You can't do that: {reading.reason or 'nothing here can make it happen'}."
            return text, "decline", [("prose", text)]
        passage = RoundPassage(rnd, self.world.player_id)
        intent = reading.intent if reading.kind == "question" else None
        text, record = call_model(
            self.llm, key=f"r{rnd.number}:narrator:{len(calls)}", role="narrator", actor="narrator",
            why="narrate round", version=NARRATOR_VERSION, system=narrator_system(self.world),
            user=narrator_user(rnd, player_input, intent, passage, ends=rnd.state.ending is not None), schema=None,
            default=passage.engine_text(), check=passage.check, timeout_s=self.timeout_s, on_attempt=self._attempt)
        self._call(calls, record)
        parts = passage.render(text)
        return as_text(parts), "model" if record.outcome in ("ok", "retried") else "fallback", parts

    # ------------------------------------------------------------------ bookkeeping

    def _remember(self, rnd: Round, said: str, reading: InterpreterReply, time_passed: bool) -> None:
        ok = [r for r in rnd.records if r["kind"] == "verdict" and r.get("actor") == self.world.player_id]
        outcome = "; ".join(("done: " if r["ok"] else "refused: ") + r["message"] for r in ok) or reading.kind
        spoke_to = [t for line in rnd.lines if line["speaker"] == self.world.player_id
                    for t in (["everyone"] if line["everyone"] else line["to"]) if t not in line.get("unheard", [])]
        entry = {"turn": rnd.number, "said": said, "intent": reading.intent, "outcome": outcome,
                 "time_passed": time_passed, **({"spoke_to": spoke_to} if spoke_to else {})}
        if time_passed:
            entry.update(recap(rnd))
        rnd.state.recent.append(entry)
        del rnd.state.recent[:-RECENT_KEEP]

    def _header(self, rnd: Round) -> str:
        clock = self.world.clock[rnd.number - 1] if 0 < rnd.number <= len(self.world.clock) else ""
        routines = [a.npc + ": " + a.detail[:40] for a in aims_due(rnd)]
        return f"round {rnd.number}/{self.world.rules.max_turns}  {clock}  routines: {routines or 'none'}"

    def _call(self, calls: list[CallRecord], record: CallRecord) -> None:
        calls.append(record)
        self.live.emit(record.role, f"{record.actor} ({record.why}) {record.summary}  [{record.latency_ms} ms, "
                       f"{record.attempts} attempt(s), {record.outcome}]", **record.as_dict())

    def _attempt(self, data: dict[str, Any]) -> None:
        """A refused attempt, the moment it is refused (D53): the live log shows the retry as it runs."""
        then = "nothing will be done" if data["final"] else "sent back"
        self.live.emit("attempt", f"{data['actor']} ({data['role']}) attempt {data['attempt']} refused, {then}: "
                       f"{data['problem']}", **data)

    def _sink(self, record: dict[str, Any]) -> None:
        text = format_engine_record(record)
        if text:
            self.live.emit("engine", text, record=record)

    def _save(self, event: SocialEvent, new_events: list[ChronicleEvent]) -> None:
        if self.files is None:
            return
        save_state(self.state, self.files.state_path)
        self.files.events_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.files.events_path, "a", encoding="utf-8") as f:
            f.write(event.model_dump_json() + "\n")
        # D44: the chronicle also lives in its own file, one event per line, for anything that reads the story
        # of a session without the engine's trace (the state holds the same events, so a resume needs neither).
        with open(self.files.folder / "chronicle.jsonl", "a", encoding="utf-8") as f:
            f.writelines(e.model_dump_json() + "\n" for e in new_events)
        append_social_transcript(self.files, self.world, event)
        self.live.emit("save", f"saved state and event {event.index}")


def _logged(line: Any) -> dict[str, Any]:
    """A spoken line as logged; a line with no basis logs as before D39, so older sessions still replay."""
    return line.model_dump(exclude={"basis"} if line.basis is None else set())


def recap(rnd: Round) -> dict[str, Any]:
    """What the player perceived this round, from her view of the chronicle: the lines she heard (to whom)
    and what she saw. Only her perception, so nothing she did not witness reaches the interpreter (D39, D44)."""
    player = rnd.world.player_id
    heard, saw = [], []
    for event, sense in ChronicleView(player, NARRATOR_VIEW).events(rnd):
        if event.actor == player:
            continue
        if event.kind == "said" and sense == "full" and event.data.get("words"):
            to = "everyone" if event.data.get("everyone") else (
                ["you" if t == player else t for t in event.data.get("to", [])] or "nobody")
            heard.append({"from": event.actor, "to": to, "words": event.data["words"]})
        else:
            saw.append(render(event, sense))
    return {**({"heard": heard} if heard else {}), **({"saw": saw} if saw else {})}


def recorded_replies(event: SocialEvent) -> dict[str, str]:
    """Model replies of one round by call key, for replay."""
    replies: dict[str, str] = {}
    for call in event.calls:
        for number, raw in enumerate(call.get("raw", []), start=1):
            replies[call["key"] if number == 1 else f"{call['key']}#{number}"] = raw
    return replies


def replay_round(world: SocialWorld, event: SocialEvent) -> list[str]:
    """Re-run a logged round from recorded model replies and dice; report every difference."""
    loop = SocialLoop(world, event.state_before.model_copy(deep=True), RecordedClient(recorded_replies(event)),
                      dice=Dice(scripted=event.dice))
    try:
        again = loop.run_round(event.player_input).event
    except Exception as exc:  # a replay must report, not crash
        return [f"replay raised {type(exc).__name__}: {exc}"]
    problems = []
    strip = {"recent"}
    if again.state_after.model_dump(exclude=strip) != event.state_after.model_dump(exclude=strip):
        problems.append("state_after differs")
    if again.notices != event.notices:
        problems.append("notices differ")
    if [r for r in again.records if r["kind"] != "notice"] != [r for r in event.records if r["kind"] != "notice"]:
        problems.append("engine records differ")
    if again.narration != event.narration:
        problems.append("narration differs")
    return problems
