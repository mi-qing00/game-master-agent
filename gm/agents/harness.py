"""The one function every model call in a social world goes through (brief C7).

call_model: role, actor, why, versioned prompt, briefing -> a typed reply validated with Pydantic
and a closed-list check. An invalid reply gets one retry carrying the problem; a second failure,
an exception or a timeout returns the role's safe default. Every call is recorded (role, actor,
why, prompt version, latency, tokens, attempts, result, raw text) so a session can be replayed.
Each refused attempt keeps its own problem (`errors`) and is reported the moment it happens to an
optional `on_attempt` listener, so a live log shows a retry as it runs, not only its end (D53).

Replay and tests use a client with `reply_for(key, messages, role)`: the key names the call
("r3:npc:hunter:1"), so recorded replies come back in the right place even when calls ran in
parallel.
"""

import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import asdict, dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from gm.agents.client import ModelReply

T = TypeVar("T", bound=BaseModel)
CALL_TIMEOUT_S = 15.0
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
# A whole JSON string (kept as it is), or a comma with nothing after it but the closing bracket.
_STRING_OR_TRAILING_COMMA = re.compile(r'("(?:[^"\\]|\\.)*")|,(?=\s*[}\]])', re.DOTALL)
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="model")


@dataclass
class CallRecord:
    key: str
    role: str
    actor: str
    why: str
    prompt_version: str
    model: str | None = None  # the model that answered the last attempt
    latency_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    attempts: int = 0
    outcome: str = "ok"  # ok | retried | default | timeout | error
    summary: str = ""
    decision: dict[str, Any] | None = None  # the accepted reply as data, for the log's readers (D50)
    raw: list[str] = field(default_factory=list)
    error: str | None = None  # the last problem (kept for older readers); every problem is in `errors`
    errors: list[str] = field(default_factory=list)  # D53: one per refused attempt, in order
    notes: list[str] = field(default_factory=list)  # D53: what the reply needed and got without a retry
    messages: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self, with_messages: bool = False) -> dict[str, Any]:
        data = asdict(self)
        if not with_messages:
            data.pop("messages")
        return data


def parse_json(text: str) -> dict[str, Any]:
    cleaned = _FENCE.sub("", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("the reply holds no JSON object")
    body = cleaned[start:end + 1]
    try:
        value = json.loads(body)
    except json.JSONDecodeError as strict:
        try:
            value = json.loads(_STRING_OR_TRAILING_COMMA.sub(lambda m: m.group(1) or "", body))
        except json.JSONDecodeError:
            raise strict from None  # the model hears about its own text, not the repaired one
    if not isinstance(value, dict):
        raise ValueError("the reply must be one JSON object")
    return value


def _ask(llm: Any, key: str, messages: list[dict[str, str]], role: str, timeout_s: float) -> ModelReply:
    if hasattr(llm, "reply_for"):
        call: Callable[[], ModelReply] = lambda: llm.reply_for(key, messages, role)  # noqa: E731
    else:
        call = lambda: llm.reply(messages, role)  # noqa: E731
    return _POOL.submit(call).result(timeout=timeout_s)


Attempt = Callable[[dict[str, Any]], None]


def call_model(llm: Any, *, key: str, role: str, actor: str, why: str, version: str, system: str, user: str,
               schema: type[T] | None, default: Any, check: Callable[[Any], str | None] | None = None,
               timeout_s: float = CALL_TIMEOUT_S, on_attempt: Attempt | None = None) -> tuple[Any, CallRecord]:
    """One validated model call. schema None means plain text (the narrator). `on_attempt` hears each refused
    attempt as it happens: key, role, actor, attempt number, the problem and the raw reply."""
    record = CallRecord(key=key, role=role, actor=actor, why=why, prompt_version=version)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    record.messages = list(messages)
    started = time.perf_counter()
    for attempt in (1, 2):
        record.attempts = attempt
        try:
            reply = _ask(llm, f"{key}#{attempt}" if attempt > 1 else key, messages, role, timeout_s)
        except FutureTimeout:
            record.outcome, record.error = "timeout", f"no reply within {timeout_s:.0f} s"
            break
        except Exception as exc:  # a model error must never crash the game (principle 7)
            record.outcome, record.error = "error", f"{type(exc).__name__}: {str(exc)[:200]}"
            break
        record.raw.append(reply.text)
        record.model = reply.model
        record.prompt_tokens = (record.prompt_tokens or 0) + (reply.prompt_tokens or 0) or None
        record.completion_tokens = (record.completion_tokens or 0) + (reply.completion_tokens or 0) or None
        problem, value = _validate(reply.text, schema, check)
        if problem is None:
            record.outcome = "ok" if attempt == 1 else "retried"
            record.latency_ms = int((time.perf_counter() - started) * 1000)
            record.summary = _summary(value)
            if isinstance(value, BaseModel):
                record.decision = value.model_dump(mode="json", exclude_defaults=True)
                record.notes = [f"{name} trimmed to length" for name in getattr(value, "trimmed", [])]
            return value, record
        record.error = problem
        record.errors.append(problem)
        if on_attempt is not None:
            on_attempt({"key": key, "role": role, "actor": actor, "attempt": attempt, "problem": problem,
                        "raw": reply.text, "final": attempt == 2})
        again = "one corrected JSON object only" if schema is not None else "the corrected text only"
        messages = messages + [{"role": "assistant", "content": reply.text},
                               {"role": "user", "content": f"That reply was refused: {problem}. Reply again with "
                                                           f"{again}."}]
        record.messages = list(messages)
    else:
        record.outcome = "default"
    if record.outcome not in ("timeout", "error"):
        record.outcome = "default"
    record.latency_ms = int((time.perf_counter() - started) * 1000)
    record.summary = f"fallback ({record.outcome}): {record.error}"
    return default, record


def _validate(text: str, schema: type[BaseModel] | None, check: Callable[[Any], str | None] | None
              ) -> tuple[str | None, Any]:
    if schema is None:
        value: Any = text.strip()
        if not value:
            return "the reply was empty", None
    else:
        try:
            value = schema.model_validate(parse_json(text))
        except (ValueError, ValidationError) as exc:
            if isinstance(exc, ValidationError):
                # D53: every field's problem at once, so the one retry can fix them all.
                return "; ".join(_field_problem(e) for e in exc.errors()), None
            return str(exc), None
    problem = check(value) if check else None
    return problem, value


def _field_problem(error: Any) -> str:
    where = ".".join(str(p) for p in error.get("loc", ()))
    return f"{where}: {error.get('msg')}" if where else str(error.get("msg"))


def _summary(value: Any) -> str:
    if isinstance(value, str):
        flat = " ".join(value.split())
        return f"wrote {len(flat)} characters"
    if isinstance(value, BaseModel):
        data = value.model_dump(exclude_defaults=True)
        return json.dumps(data, ensure_ascii=False)[:200]
    return str(value)[:200]


def parallel(jobs: list[Callable[[], Any]]) -> list[Any]:
    """Run independent model calls at the same time; results come back in job order (C5)."""
    if len(jobs) <= 1:
        return [job() for job in jobs]
    with ThreadPoolExecutor(max_workers=len(jobs), thread_name_prefix="npc") as pool:
        return list(pool.map(lambda job: job(), jobs))


class RecordedClient:
    """Replays recorded model replies by call key (replay and regression tests)."""

    model = "recorded"

    def __init__(self, replies: dict[str, str]) -> None:
        self.replies = dict(replies)

    def reply_for(self, key: str, messages: list[dict[str, str]], role: str) -> ModelReply:
        if key not in self.replies:
            raise KeyError(f"no recorded reply for {key}")
        return ModelReply(text=self.replies[key])

    def reply(self, messages: list[dict[str, str]], role: str) -> ModelReply:
        raise RuntimeError("RecordedClient needs a call key")
