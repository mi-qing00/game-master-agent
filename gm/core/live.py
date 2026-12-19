"""The live system log: telemetry for whoever runs or debugs the game, one record the moment each thing happens.

It is not the player's output: what the player is shown comes back from the round as plain data
(gm.engine.session.output, D63). This log records the system at work while a round runs: each model call and
refused attempt, each engine verdict, each save. Each record is one JSON line in saves/<session>/live.jsonl,
flushed straight away, so `tail -f` shows the agents working and a crash mid-round still leaves a record of how
far the round got. Listeners (the terminal's demo and debug views, later a web trace) get the same records as they
are written.
"""

import datetime
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

Record = dict[str, Any]
Listener = Callable[[Record], None]

# Record sources besides the agent roles (a model call's record carries its role: planner, npc, narrator, judge).
TURN, ENGINE, ATTEMPT, SAVE = "turn", "engine", "attempt", "save"


class LiveLog:
    def __init__(self, path: Path | None, listeners: list[Listener] | None = None) -> None:
        self.path = path
        self.listeners = list(listeners or [])
        self.turn: int | None = None
        self._turn_started: float | None = None
        self._lock = threading.Lock()  # D53: NPC calls run in parallel and report attempts from their threads

    def emit(self, source: str, text: str, **data: Any) -> Record:
        record: Record = {
            "time": datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
            "turn": self.turn,
            "source": source,
            "text": text,
        }
        if data:
            record["data"] = data
        with self._lock:
            if self.path is not None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
                    f.flush()
            for listener in self.listeners:
                listener(record)
        return record

    def start_turn(self, number: int, player_input: str) -> None:
        """number: the player message number, 1 for the first, the same as state.turn and the journal."""
        self.turn = number
        self._turn_started = time.monotonic()
        self.emit(TURN, f'input "{player_input}"', input=player_input)

    def end_turn(self, model_calls: int, lines: int, source: str) -> None:
        seconds = time.monotonic() - (self._turn_started or time.monotonic())
        self.emit(TURN, f"done: {model_calls} model calls, {lines} spoken lines, {seconds:.1f} s, logged",
                  model_calls=model_calls, lines=lines, seconds=round(seconds, 2), narration_source=source)
        self._turn_started = None


def read_live(path: Path) -> list[Record]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def format_record(record: Record) -> str:
    """One aligned line: local time, source, text. Used by the CLI and by scripts/tail_live.py."""
    stamp = datetime.datetime.fromisoformat(record["time"]).astimezone().strftime("%H:%M:%S.%f")[:-3]
    turn = f"[{record['turn']}]" if record.get("turn") is not None else "[-]"
    head = f"{stamp}  {turn:<5} {record['source']:<9} "
    first, *rest = record["text"].split("\n")
    return "\n".join([head + first, *(" " * len(head) + "  " + line for line in rest)])
