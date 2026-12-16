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

from gm.core.storage import SessionFiles
from gm.models import Event, Step
from gm.tool_engine.prompts import NARRATE, parse_action
from gm.tool_engine.storage import read_events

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


def _appended(old: list, new: list) -> list | None:
    """The items added to the end of a list, also when old items fell off the front (a memory kept to its
    last N entries). None when the change is not an append."""
    for dropped in range(len(old)) if old else [0]:  # keep at least one old item, so [1, 3] -> [2, 1] is a change
        kept = old[dropped:]
        if new[: len(kept)] == kept and len(new) > len(kept):
            return new[len(kept):]
    return None


def state_changes(step: Step) -> list[str]:
    before = _flatten(step.state_before.model_dump(mode="json"))
    after = _flatten(step.state_after.model_dump(mode="json"))
    lines = []
    for key in sorted(set(before) | set(after)):
        old_value, new_value = before.get(key), after.get(key)
        if key == "turn" or old_value == new_value:
            continue
        if isinstance(old_value, list) and isinstance(new_value, list) and (old_value or len(new_value) == 1):
            added = _appended(old_value, new_value)
            if added is not None:
                for item in added:
                    shown = item.get("text", item) if isinstance(item, dict) else item
                    lines.append(f"`{key}` + {json.dumps(shown, ensure_ascii=False)}")
                continue
        old = json.dumps(old_value, ensure_ascii=False)
        new = json.dumps(new_value, ensure_ascii=False)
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
    rolls = step.dice or step.player.rolls + [r for c in step.monsters for r in c.rolls]
    if rolls:
        rows.append(("Dice", ", ".join(str(r) for r in rolls)))
    if step.initiative:
        order = step.state_after.initiative or list(step.initiative)
        rows.append(("Initiative", ", ".join(f"{n} {step.initiative[n]}" for n in order)))
    for i, call in enumerate(step.monsters):
        when = "before you" if i < step.monsters_first else "after you"
        rows.append((f"{call.actor.capitalize()}'s turn ({when})",
                     f"{call.proposal.get('action')}: {call.result.message}"))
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
            "Each turn shows every model call in order: which role made it (planner, NPC voice, narrator), "
            "exactly what was fed to it, its reasoning and raw reply, and for planner actions how the engine "
            "responded. Open this file in VS Code's Markdown preview (Cmd+Shift+V) or on GitHub.",
            "",
            _details("<b>System prompts</b> (planner and narrator; sent at the start of every call)",
                     "```text\n" + system_prompt + "\n```"),
            "",
        ]
    )


ROLE_TITLES = {"planner": "Planner", "npc": "NPC voice", "narrator": "Narrator", "epilogue": "Epilogue writer"}


def _call_title(call: dict[str, Any], number: int, proposal: dict[str, Any] | None) -> str:
    role = call.get("role", "planner")
    title = ROLE_TITLES.get(role, role)
    if role == "npc":
        title += f" ({call.get('npc')})"
    if role == "planner":
        if call.get("format_error"):
            decision = "unreadable reply"
        elif call.get("refused"):
            decision = f"wanted `{proposal['action']}`, over budget" if proposal else "over budget"
        elif proposal and proposal["action"] in (NARRATE, "done"):
            decision = "done"
        elif proposal:
            decision = f"`{proposal['action']}`"
        else:
            decision = "?"
        title += f" · {decision}"
        try:
            intent = json.loads(call.get("raw", "")).get("intent")
        except (json.JSONDecodeError, AttributeError):
            intent = None
        if intent:
            title += f" · intent *{intent}*"
    timing = f"{call.get('latency_ms', 0):,} ms"
    if call.get("prompt_tokens") is not None:
        timing += f" · {call['prompt_tokens']:,} in / {call.get('completion_tokens') or 0:,} out"
    if call.get("reasoning_setting"):
        timing += f" · reasoning {call['reasoning_setting']}"
    return f"### {number}. {title} · {timing}"


def _fed(call: dict[str, Any]) -> list[str]:
    out = []
    for message in call.get("input_messages", []):
        content = message["content"]
        if message["role"] == "assistant":
            continue
        if message["role"] == "system":
            if call.get("role") in ("npc", "epilogue"):
                out += [_details("System prompt for this role", "```text\n" + content + "\n```"), ""]
            continue
        if content.startswith("RESULT"):
            try:
                payload = json.loads(content.split("\n", 1)[1])
                verdict = "ok" if payload.get("ok") else f"refused: {payload.get('reason')}"
                out += [_details(f"Fed to the model: RESULT ({verdict})", _json(payload)), ""]
                continue
            except (IndexError, json.JSONDecodeError):
                pass
        label = content.split("\n", 1)[0].strip().rstrip(":")[:60]
        out += [_details(f"Fed to the model: {label}", "```text\n" + content + "\n```", open_=True), ""]
    return out


def render_event(event: Event) -> str:
    calls = event.trace.get("calls", [])
    timed = [c for c in calls if "latency_ms" in c]
    seconds = sum(c["latency_ms"] or 0 for c in timed) / 1000
    tokens_in = sum(c.get("prompt_tokens") or 0 for c in timed)
    tokens_out = sum(c.get("completion_tokens") or 0 for c in timed)
    clock = event.timestamp[11:19] + " UTC"
    is_epilogue = event.player_input == EPILOGUE_INPUT

    out: list[str] = ["---", ""]
    if is_epilogue:
        out += ["## Epilogue", "", f"`{clock}` · {len(timed)} model call · {seconds:.1f} s", ""]
    else:
        mode = event.observation.get("mode", "?")
        out += [
            f"## Turn {event.index + 1} · \"{event.player_input}\"",
            "",
            f"`{clock}` · mode **{mode}** · tool budget {event.observation.get('tool_budget', '?')} · "
            f"{len(timed)} model calls · {seconds:.1f} s · {tokens_in:,} tokens in / {tokens_out:,} out",
            "",
        ]

    steps = iter(event.steps)
    for number, call in enumerate(calls, start=1):
        if "error" in call:
            out += [f"### {number}. ❌ Model error", "", f"`{call['error']}`", ""]
            continue
        role = call.get("role", "planner")
        proposal, _ = parse_action(call.get("raw", "")) if role == "planner" else (None, "")
        out += [_call_title(call, number, proposal), ""]
        out += _fed(call)
        if call.get("reasoning_setting_rejected"):
            rejected = call["reasoning_setting_rejected"]
            out += [f"*The API rejected this reasoning setting; retried without it.* `{rejected}`", ""]
        if call.get("reasoning"):
            out += ["**Reasoning**", "", _quote(call["reasoning"]), ""]
        if role == "planner":
            try:
                reply_block = _json(json.loads(call.get("raw", "")))
            except json.JSONDecodeError:
                reply_block = "```text\n" + call.get("raw", "") + "\n```"
            out += ["**Reply**", "", reply_block, ""]
            if call.get("format_error"):
                out += [f"**Agent:** could not parse the reply ({call['format_error']}); asked again.", ""]
            elif call.get("refused"):
                out += [f"**Agent:** refused ({call['refused']}) and told the planner to finish.", ""]
            elif proposal and proposal["action"] not in (NARRATE, "done"):
                step = next(steps, None)
                if step is not None:
                    out += _engine_block(step) + [""]
                if call.get("budget_used"):
                    note = "that used the last action for this message; the planner is not asked again."
                    out += [f"**Agent:** {note}", ""]
        else:
            out += ["**Reply**", "", _quote(call.get("raw", "") or "(empty)"), ""]

    if event.dialogue:
        out += ["### NPC lines and reactions recorded by the engine", ""]
        for line in event.dialogue:
            facts = ", ".join(f"`{f}`" for f in line.facts_given) or "none"
            gesture = f"*{line.gesture}* " if line.gesture else ""
            words = f'"{line.line}"' if line.line else "(no words)"
            act = line.dialogue or line.topic or "no act"
            if line.about:
                act += f" {line.about}"
            out += [f"- **{line.npc}** ({line.mode}, {act}, facts shared: {facts}): {gesture}{words}"]
        out += [""]

    source = event.trace.get("narration_source", "model")
    label = {"model": "from the narrator", "fallback": "fallback written by the engine",
             "model_error": "model unavailable", "clarify": "the game master asks back (no narrator call)"
             }.get(source, source)
    out += [f"### {'Epilogue' if is_epilogue else 'Narration'} · {label}", "", _quote(event.narration or ""), ""]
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
