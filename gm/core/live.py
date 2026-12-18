"""The live system log: one record the moment each thing happens during a turn.

events.jsonl and transcript.md are written once, when a turn is finished. This log is written
while the turn runs: a model call starting and returning, the engine's verdict on each tool call,
monster moves, notices and every save. Each record is one JSON line in saves/<session>/live.jsonl,
flushed straight away, so `tail -f` shows the agent working and a crash mid-turn still leaves
a record of how far the turn got (state.json is saved after every step; this explains why it moved).

Listeners (the CLI, later a GUI) receive the same records as they are written.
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

# Record sources, used by the CLI to pick a colour.
TURN, PLANNER, NPC, NARRATOR, EPILOGUE, ENGINE, MONSTER, NOTICE, SAVE, AGENT, ERROR = (
    "turn", "planner", "npc", "narrator", "epilogue", "engine", "monster", "notice", "save", "agent", "error",
)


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

    def end_turn(self, model_calls: int, steps: int, source: str) -> None:
        seconds = time.monotonic() - (self._turn_started or time.monotonic())
        self.emit(TURN, f"done: {model_calls} model calls, {steps} tool calls, {seconds:.1f} s, logged",
                  model_calls=model_calls, steps=steps, seconds=round(seconds, 2), narration_source=source)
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
