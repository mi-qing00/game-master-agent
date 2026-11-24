"""A human-readable transcript of every turn, written by the engine as the game runs.

saves/<session>/transcript.md shows, for each player message:
  - what the agent was given (the player's words and the observation),
  - each model call: what was fed to it, its reasoning, its raw reply and its decision,
  - how the engine responded (legal or not, dice, monster replies, state changes, notices),
  - the final narration and the notices the player saw.

It is rendered from the same Event objects as events.jsonl, so it can always be rebuilt
from the log with scripts/show_log.py. Open it in VS Code's Markdown preview or on GitHub.
"""

import datetime
import json
from typing import Any

from gm.llm import NARRATE, parse_action
from gm.models import Event, Step
from gm.storage import SessionFiles, read_events

EPILOGUE_INPUT = "(epilogue)"


def compact_json(value: Any, indent: int = 0, width: int = 88) -> str:
    """Indented JSON that keeps short lists and objects on one line, so it reads like a form."""
    one_line = json.dumps(value, ensure_ascii=False)
    if len(one_line) + indent <= width or not isinstance(value, (dict, list)) or not value:
        return one_line
    pad, inner = " " * indent, " " * (indent + 2)
    if isinstance(value, list):
        items = [inner + compact_json(v, indent + 2, width) for v in value]
        return "[\n" + ",\n".join(items) + "\n" + pad + "]"
    items = []
    for key, inner_value in value.items():
        label = f"{inner}{json.dumps(key)}: "
        flat = json.dumps(inner_value, ensure_ascii=False)
        body = flat if len(label) + len(flat) <= width else compact_json(inner_value, indent + 2, width)
        items.append(label + body)
    return "{\n" + ",\n".join(items) + "\n" + pad + "}"


def _json(value: Any) -> str:
    return "```json\n" + compact_json(value) + "\n```"


def _quote(text: str) -> str:
    return "\n".join("> " + line if line.strip() else ">" for line in text.strip().splitlines())


def _details(summary: str, body: str, open_: bool = False) -> str:
    return f"<details{' open' if open_ else ''}>\n<summary>{summary}</summary>\n\n{body}\n\n</details>"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", "<br>")


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, inner in value.items():
            out.update(_flatten(inner, f"{prefix}.{key}" if prefix else str(key)))
        return out
    return {prefix: value}


def state_changes(step: Step) -> list[str]:
    before = _flatten(step.state_before.model_dump(mode="json"))
    after = _flatten(step.state_after.model_dump(mode="json"))
    lines = []
    for key in sorted(set(before) | set(after)):
        if key == "turn" or before.get(key) == after.get(key):
            continue
        old = json.dumps(before.get(key), ensure_ascii=False)
        new = json.dumps(after.get(key), ensure_ascii=False)
        lines.append(f"`{key}`: {old} → {new}")
    return lines


def _fed_label(content: str) -> str:
    first = content.split("\n", 1)[0].strip().rstrip(":")
    if first.startswith("TOOL RESULT"):
        try:
            payload = json.loads(content.split("\n", 1)[1])
            verdict = "ok" if payload.get("ok") else f"refused: {payload.get('reason')}"
            return f"Fed to the model: TOOL RESULT ({verdict})"
        except (IndexError, json.JSONDecodeError):
            return "Fed to the model: TOOL RESULT"
    return f"Fed to the model: {first}"


def _fed_body(content: str) -> str:
    head, _, rest = content.partition("\n")
    if head.startswith("TOOL RESULT"):
        try:
            return _json(json.loads(rest))
        except json.JSONDecodeError:
            pass
    return "```text\n" + content + "\n```"


def _engine_block(step: Step) -> list[str]:
    result = step.player.result
    if result.ok:
        lines = [f"**Engine:** ✅ **LEGAL** · {result.message}"]
    else:
        lines = [f"**Engine:** ❌ **REFUSED** `{result.reason}` · {result.message}"]
    rows = []
    rolls = step.player.rolls + [r for c in step.monsters for r in c.rolls]
    if rolls:
        rows.append(("Dice", ", ".join(str(r) for r in rolls)))
    for call in step.monsters:
        rows.append((f"{call.actor.capitalize()}'s turn", f"{call.proposal.get('action')}: {call.result.message}"))
    changes = state_changes(step)
    rows.append(("State changes", "<br>".join(changes) if changes else "none"))
    rows.append(("Notices shown to player", "<br>".join(n.text for n in step.notices) or "none"))
    lines += ["", "| Check | Result |", "| --- | --- |"]
    lines += [f"| {name} | {_cell(value)} |" for name, value in rows]
    return lines


def render_header(files: SessionFiles, system_prompt: str, model: str) -> str:
    started = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")
    return "\n".join(
        [
            f"# Game transcript · session `{files.session_id}`",
            "",
            f"Model `{model}` · started {started}",
            "",
            "Each turn shows what the agent was given, every model call (what was fed to it, its reasoning, "
            "its raw reply and its decision), how the engine responded, and the final narration. "
            "Open this file in VS Code's Markdown preview (Cmd+Shift+V) or on GitHub.",
            "",
            _details("<b>System prompt</b> (sent at the start of every turn)", "```text\n" + system_prompt + "\n```"),
            "",
        ]
    )


def render_event(event: Event) -> str:
    calls = event.trace.get("calls", [])
    timed = [c for c in calls if "latency_ms" in c]
    seconds = sum(c["latency_ms"] or 0 for c in timed) / 1000
    tokens_in = sum(c.get("prompt_tokens") or 0 for c in timed)
    tokens_out = sum(c.get("completion_tokens") or 0 for c in timed)
    clock = event.timestamp[11:19] + " UTC"

    out: list[str] = ["---", ""]
    if event.player_input == EPILOGUE_INPUT:
        out += ["## Epilogue", ""]
        out += [f"`{clock}` · {len(timed)} model call · {seconds:.1f} s", ""]
        summary = _json(event.observation.get("summary"))
        out += [_details("Summary computed by the engine from the log", summary, True), ""]
    else:
        mode = event.observation.get("mode", "?")
        budget = event.observation.get("tool_budget", "?")
        out += [f"## Turn {event.index + 1} · \"{event.player_input}\"", ""]
        out += [
            f"`{clock}` · mode **{mode}** · tool budget {budget} · {len(timed)} model calls · "
            f"{seconds:.1f} s · {tokens_in:,} tokens in / {tokens_out:,} out",
            "",
            "### What the agent was given",
            "",
            f"**Player typed:** {event.player_input}",
            "",
        ]
        first_user = next(
            (m["content"] for c in calls[:1] for m in c.get("input_messages", []) if m["role"] == "user"), ""
        )
        if "RECENT STORY" in first_user:
            recent = first_user.split("OBSERVATION:", 1)[0].strip()
            out += [_details("Recent story sent for tone", "```text\n" + recent + "\n```"), ""]
        out += [_details("Observation: what the character perceives", _json(event.observation), True), ""]

    steps = iter(event.steps)
    for number, call in enumerate(calls, start=1):
        if "error" in call:
            out += [f"### Model call {number} · ❌ error", "", f"**Model error:** `{call['error']}`", ""]
            continue
        proposal, _ = parse_action(call.get("raw", ""))
        if call.get("format_error"):
            decision = "unreadable reply"
        elif call.get("refused"):
            decision = f"asked for `{proposal['action']}` but was over budget" if proposal else "over budget"
        elif proposal and proposal["action"] == NARRATE:
            decision = "narrate"
        elif proposal:
            decision = f"call `{proposal['action']}`"
        else:
            decision = "?"
        timing = f"{call.get('latency_ms', 0):,} ms"
        if call.get("prompt_tokens") is not None:
            timing += f" · {call['prompt_tokens']:,} in / {call.get('completion_tokens') or 0:,} out"
        out += [f"### Model call {number} · {decision} · {timing}", ""]

        if number > 1:
            for message in call.get("input_messages", []):
                if message["role"] == "user":
                    out += [_details(_fed_label(message["content"]), _fed_body(message["content"])), ""]

        if call.get("reasoning"):
            out += ["**Reasoning**", "", _quote(call["reasoning"]), ""]
        try:
            reply_block = _json(json.loads(call.get("raw", "")))
        except json.JSONDecodeError:
            reply_block = "```text\n" + call.get("raw", "") + "\n```"
        out += ["**Reply**", "", reply_block, ""]

        if call.get("format_error"):
            out += [f"**Agent:** could not parse the reply ({call['format_error']}). Asked the model to try again.", ""]
        elif call.get("refused"):
            out += [f"**Agent:** refused the tool call ({call['refused']}) and told the model to narrate.", ""]
        elif proposal and proposal["action"] != NARRATE and event.player_input != EPILOGUE_INPUT:
            step = next(steps, None)
            if step is not None:
                out += _engine_block(step) + [""]

    source = event.trace.get("narration_source", "model")
    label = {"model": "from the model", "fallback": "fallback written by the engine",
             "model_error": "model unavailable"}.get(source, source)
    out += [f"### {'Epilogue' if event.player_input == EPILOGUE_INPUT else 'Narration'} · {label}", ""]
    out += [_quote(event.narration or ""), ""]
    notices = [n.text for s in event.steps for n in s.notices]
    if notices:
        out += ["### Notices shown to the player", "", *[f"- {n}" for n in notices], ""]
    return "\n".join(out)


def transcript_path(files: SessionFiles):
    return files.folder / "transcript.md"


def append_transcript(event: Event, files: SessionFiles, system_prompt: str, model: str) -> None:
    path = transcript_path(files)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        if path.stat().st_size == 0:
            f.write(render_header(files, system_prompt, model) + "\n")
        f.write(render_event(event) + "\n")


def rebuild_transcript(files: SessionFiles, system_prompt: str, model: str) -> int:
    """Rewrite transcript.md from events.jsonl. Returns the number of events rendered."""
    events = read_events(files.events_path)
    path = transcript_path(files)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render_header(files, system_prompt, model) + "\n")
        for event in events:
            f.write(render_event(event) + "\n")
    return len(events)
