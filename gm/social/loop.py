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

Every model call goes through gm.core.harness.call_model; a failed call falls back to the role's safe
default (interpreter: clarify; NPC: no action; narrator: plain system lines).
"""

import datetime
import time
from dataclasses import dataclass, field
from typing import Any

from gm.core.dice import Dice
from gm.core.harness import CALL_TIMEOUT_S, CallRecord, RecordedClient, call_model, parallel
from gm.core.live import Listener, LiveLog
from gm.core.storage import save_state
from gm.models.social import QueuedTurn, SocialEvent, SocialState, SocialWorld
from gm.models.social_protocol import ChoiceReply, InterpreterReply, NpcReply, WitnessReply
from gm.social.engine import (
    aims_due,
    apply_npc_turn,
    apply_verdicts,
    end_round,
    invariants,
    order_queue,
    player_action,
    run_schedules,
)
from gm.social.grid import area_of
from gm.social.log import append_social_transcript, format_engine_record
from gm.social.prompts.interpreter import INTERPRETER_VERSION, check_interpreter, interpreter_system, interpreter_user
from gm.social.prompts.narrator import NARRATOR_VERSION, dialogue, dialogue_lines, narrator_system, narrator_user
from gm.social.prompts.npc import (
    CHOICE_VERSION,
    NPC_VERSION,
    WITNESS_VERSION,
    check_npc,
    choice_user,
    npc_system,
    npc_user,
    witness_system,
    witness_user,
)
from gm.social.prompts.views import lines_heard
from gm.social.round import Round, resolve_choice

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
    prose: str = ""        # the narration alone, without the dialogue
    spoken: list[tuple[str, str]] = field(default_factory=list)  # (who, what), word for word (D25)

    @property
    def time_passed(self) -> bool:
        return self.event.time_passed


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

        reading, record = call_model(
            self.llm, key=f"r{rnd.number}:interpreter:player", role="planner", actor="player", why="read message",
            version=INTERPRETER_VERSION, system=interpreter_system(rnd), user=interpreter_user(rnd, player_input),
            schema=InterpreterReply, default=CLARIFY_DEFAULT, check=check_interpreter(rnd),
            timeout_s=self.timeout_s)
        self._call(calls, record)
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

        narration, source, prose, spoken = self._narrate(rnd, player_input, reading, calls, time_passed)
        self._remember(rnd, player_input, reading, time_passed)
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
        self._save(event)
        self.live.end_turn(len(calls), len(rnd.lines), source)
        return RoundOutcome(event=event, narration=narration, notices=rnd.notices, ended=self.ended, calls=calls,
                            source=source, prose=prose, spoken=spoken)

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
        pending: list[QueuedTurn] = [*state.carried, *rnd.queue]
        state.carried, rnd.queue = [], []
        aims = aims_due(rnd)
        acted: list[str] = []
        deferred: list[dict[str, str]] = []
        dropped: list[dict[str, str]] = []
        used = 0
        while state.ending is None:
            entries = [e for e in order_queue(world, pending + aims)
                       if e.npc not in acted and state.characters[e.npc].alive]
            if not entries:
                break
            wave = entries[:max(0, budget - used)]
            for entry in entries[len(wave):]:
                if entry.why in ("addressed", "reaction"):
                    state.carried.append(entry)
                    deferred.append({"npc": entry.npc, "why": entry.why, "reason": "budget"})
                else:
                    dropped.append({"npc": entry.npc, "why": entry.why, "reason": "budget"})
            if not wave:
                break
            rnd.log("queue", wave=[f"{e.npc} ({e.why})" for e in wave])
            # Who addressed each NPC is fixed when its call is built, so the reply check and the engine
            # agree on whom its words go to even after earlier replies in this wave add lines (review T3).
            addressed = [self._addressed_by(rnd, entry) for entry in wave]
            jobs = [self._npc_job(rnd, entry, by) for entry, by in zip(wave, addressed, strict=True)]
            for entry in wave:
                rnd.witnesses.pop(entry.npc, None)
            results = parallel(jobs)
            used += len(wave)
            pending = []
            for entry, by, (reply, record) in zip(wave, addressed, results, strict=True):
                self._call(calls, record)
                acted.append(entry.npc)
                apply_npc_turn(rnd, entry.npc, reply, by)
                for new in rnd.queue:
                    if new.npc in acted:
                        new.why = "addressed" if new.why == "addressed" else new.why
                        state.carried.append(new)
                        deferred.append({"npc": new.npc, "why": new.why, "reason": "already acted"})
                    else:
                        pending.append(new)
                rnd.queue = []
            aims = [a for a in aims if a.npc not in acted]
        used += self._witnesses(rnd, calls, acted, budget - used)
        used += self._choices(rnd, calls, budget - used)
        state.carried += rnd.next_round
        for entry in state.carried:
            entry.since = rnd.number
        info = {"acted": acted, "deferred": deferred, "dropped": dropped, "calls": used}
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
        system, user = npc_system(rnd, entry.npc), npc_user(rnd, entry.npc, entry.why, entry.detail)
        check = check_npc(rnd, entry.npc, addressed_by)
        key = f"r{rnd.number}:npc:{entry.npc}"

        def job() -> tuple[NpcReply, CallRecord]:
            return call_model(self.llm, key=key, role="npc", actor=entry.npc, why=f"{entry.why}: {entry.detail}",
                              version=NPC_VERSION, system=system, user=user, schema=NpcReply, default=NpcReply(),
                              check=check, timeout_s=self.timeout_s)
        return job

    def _witnesses(self, rnd: Round, calls: list[CallRecord], acted: list[str], left: int) -> int:
        carried = {e.npc for e in rnd.state.carried}
        who = [n for n in rnd.witnesses if n not in acted and n not in carried and rnd.state.characters[n].alive]
        if not who:
            return 0
        if left <= 0:
            rnd.log("queue", skipped_witnesses=who, reason="budget")
            return 0
        reply, record = call_model(
            self.llm, key=f"r{rnd.number}:witness:batch", role="npc", actor=",".join(who), why="witness judgments",
            version=WITNESS_VERSION, system=witness_system(), user=witness_user(rnd, who), schema=WitnessReply,
            default=WitnessReply(), timeout_s=self.timeout_s)
        self._call(calls, record)
        for npc in who:
            apply_verdicts(rnd, npc, reply.beliefs.get(npc, {}), reply.judgments.get(npc, []))
        return 1

    def _choices(self, rnd: Round, calls: list[CallRecord], left: int) -> int:
        used = 0
        while rnd.choices:
            npc, kept, new = rnd.choices.pop(0)
            choice = None
            if used < left:
                system, user = choice_user(rnd, npc, kept, new)
                reply, record = call_model(
                    self.llm, key=f"r{rnd.number}:choice:{npc}:{kept}", role="npc", actor=npc, why="one werewolf",
                    version=CHOICE_VERSION, system=system, user=user, schema=ChoiceReply, default=None,
                    timeout_s=self.timeout_s)
                self._call(calls, record)
                choice = reply.believe if reply else None
                used += 1
            resolve_choice(rnd, npc, kept, new, choice)
        return used

    def _narrate(self, rnd: Round, player_input: str, reading: InterpreterReply, calls: list[CallRecord],
                 time_passed: bool) -> tuple[str, str, str, list[tuple[str, str]]]:
        """(narration with dialogue, source, narration alone, dialogue as (who, what) pairs)."""
        if reading.kind == "clarify":
            text = reading.question or CLARIFY_DEFAULT.question or ""
            return text, "clarify", text, []
        if reading.kind == "decline" and not time_passed:
            text = f"You can't do that: {reading.reason or 'nothing here can make it happen'}."
            return text, "decline", text, []
        heard = lines_heard(rnd, self.world.player_id)
        ending = self.world.endings[rnd.state.ending].epilogue if rnd.state.ending else None
        intent = reading.intent if reading.kind == "question" else None
        fallback = self._fallback(rnd, heard, ending)
        text, record = call_model(
            self.llm, key=f"r{rnd.number}:narrator:{len(calls)}", role="narrator", actor="narrator",
            why="narrate round", version=NARRATOR_VERSION, system=narrator_system(self.world),
            user=narrator_user(rnd, player_input, intent, heard, ending), schema=None, default=fallback,
            timeout_s=self.timeout_s)
        self._call(calls, record)
        spoken = dialogue_lines(rnd, heard, self.world.player_id)
        said = "\n".join(f"{who} {what}" for who, what in spoken)
        story = "\n\n".join(part for part in (text.strip(), said) if part)
        return story, "model" if record.outcome in ("ok", "retried") else "fallback", text.strip(), spoken

    def _fallback(self, rnd: Round, heard: list[dict[str, Any]], ending: str | None) -> str:
        """Plain system lines when the narrator fails (principle 7)."""
        parts = [n["text"] for n in rnd.notices if n["kind"] != "roll"]
        if ending:
            parts.append(ending)
        return " ".join(parts) or ("" if dialogue(rnd, heard, self.world.player_id) else
                                   "The fire crackles. Nobody moves.")

    # ------------------------------------------------------------------ bookkeeping

    def _remember(self, rnd: Round, said: str, reading: InterpreterReply, time_passed: bool) -> None:
        ok = [r for r in rnd.records if r["kind"] == "verdict" and r.get("actor") == self.world.player_id]
        outcome = "; ".join(("done: " if r["ok"] else "refused: ") + r["message"] for r in ok) or reading.kind
        spoke_to = [t for line in rnd.lines if line["speaker"] == self.world.player_id
                    for t in (["everyone"] if line["shout"] else line["to"])]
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

    def _sink(self, record: dict[str, Any]) -> None:
        text = format_engine_record(record)
        if text:
            self.live.emit("engine", text, record=record)

    def _save(self, event: SocialEvent) -> None:
        if self.files is None:
            return
        save_state(self.state, self.files.state_path)
        self.files.events_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.files.events_path, "a", encoding="utf-8") as f:
            f.write(event.model_dump_json() + "\n")
        append_social_transcript(self.files, self.world, event)
        self.live.emit("save", f"saved state and event {event.index}")


def _logged(line: Any) -> dict[str, Any]:
    """A spoken line as logged; a line with no basis logs as before D39, so older sessions still replay."""
    return line.model_dump(exclude={"basis"} if line.basis is None else set())


def recap(rnd: Round) -> dict[str, Any]:
    """What the player perceived this round, from the round's own log: the lines she heard (to whom) and what
    she saw. Only her perception, so nothing she did not witness reaches the interpreter (D39)."""
    player = rnd.world.player_id
    heard = []
    for line in rnd.lines:
        if line["speaker"] == player or player not in line["listeners"] or not line["words"]:
            continue
        to = "everyone" if line["shout"] else ["you" if t == player else t for t in line["to"]] or "nobody"
        heard.append({"from": line["speaker"], "to": to, "words": line["words"]})
    memory = rnd.state.characters[player].memory
    saw = [m.text for m in memory if m.round == rnd.number and m.kind == "saw"]
    saw += [n["text"] for n in rnd.notices if n["kind"] == "world" and n["text"] not in saw]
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
