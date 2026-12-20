"""Readable lines for the live log and the transcript of a social world (brief C6)."""

import json
from pathlib import Path
from typing import Any

from gm.engine.models.world import SocialEvent, SocialWorld

TRANSCRIPT = "transcript.md"


def format_engine_record(r: dict[str, Any]) -> str:
    """One line per engine record; empty for records that are only data."""
    kind = r["kind"]
    if kind == "interpreter":
        return (f"interpreter: {r['reading']} move={r.get('move')} command={r.get('command')} "
                f"{json.dumps(r.get('params'))} "
                f"facts={r.get('facts')} persuade={r.get('persuade')} manner={r.get('manner')}")
    if kind == "verdict":
        head = "ok" if r["ok"] else f"REFUSED ({r.get('reason')})"
        return f"{r['actor']} {r['command']} {json.dumps(r['params'], ensure_ascii=False)[:120]}: {head} {r['message']}"
    if kind == "perceived":
        return f"  perceived by {', '.join(r['by'])}"
    if kind == "chronicle":
        seen = ", ".join(w if s == "full" else f"{w} (partly)" for w, s in r["witnesses"].items())
        return f"  chronicle #{r['seq']} {r['event_kind']}: {r['text'][:100]}  [{seen}]"
    if kind == "appraisal":
        crossed = f"  ** {r['crossed']} **" if r.get("crossed") else ""
        return (f"  appraisal {r['npc']} -> {r['toward']}: {r['category']} ({r['detector']}) {r['change']:+d} "
                f"= {r['label']}{crossed}")
    if kind == "belief":
        extra = r.get("strength") or r.get("reason")
        return f"  belief {r['who']}: {r['stance']} {r['fact']} ({extra}, from {r.get('source', '-')})"
    if kind == "journal":
        return f"  journal: you {'know' if r['strength'] == 'strong' else 'heard from ' + r['source']}: {r['fact']}"
    if kind == "belief_known":
        return f"  {r['who']} already knows {r['fact']} ({r['held']}); from {r['source']}: nothing new"
    if kind == "belief_support":
        return f"  support {r['who']}: {r['fact']} now said by {', '.join(r['speakers'])}"
    if kind == "support_refused":
        return f"  support {r['who']}: {r['fact']} not counted from {r['speaker']} (doubted)"
    if kind == "claim":
        return f"  claim {r['claim']}: {r['speaker']} -> {r['listener']}: {r['fact']}"
    if kind == "persuasion" and r.get("already_rolled"):
        return (f"  persuasion {r['speaker']} -> {r['listener']}: already rolled this round: "
                f"{'success' if r['success'] else 'fail'}")
    if kind == "persuasion":
        return (f"  persuasion {r['speaker']} -> {r['listener']}: d20 {r['roll']} {r['bonus']:+d} vs {r['dc']} "
                f"({r['attitude']}): {'success' if r['success'] else 'fail'}")
    if kind in ("contradiction", "clue", "rule", "standoff", "ending", "one_werewolf", "claim_skipped",
                "schedule", "conversation", "queue", "queue_done", "attempt", "invariant_failed", "dropped",
                "facts_dropped", "status_ended", "gesture", "ignored", "manner_repeat", "words_withheld",
                "addressed_absent", "move_merged", "no_audience"):
        body = {k: v for k, v in r.items() if k not in ("kind", "round")}
        return f"{kind}: {json.dumps(body, ensure_ascii=False)[:200]}"
    if kind == "effect":
        body = {k: v for k, v in r.items() if k not in ("kind", "round")}
        return f"  effect {json.dumps(body, ensure_ascii=False)[:160]}"
    return ""


def append_social_transcript(files: Any, world: SocialWorld, event: SocialEvent) -> None:
    """The transcript shows the round in full: every call's prompt summary and raw reply, every record."""
    path = Path(files.folder) / TRANSCRIPT
    lines = [f"\n## Round {event.round} - \"{event.player_input}\"",
             f"time passed: {event.time_passed}; total {event.timings.get('total_ms')} ms\n"]
    lines.append("### Model calls")
    for call in event.calls:
        lines.append(f"- **{call['role']} / {call['actor']}** ({call['why']}, {call['prompt_version']}): "
                     f"{call['outcome']}, {call['attempts']} attempt(s), {call['latency_ms']} ms, "
                     f"tokens {call.get('prompt_tokens')}/{call.get('completion_tokens')}")
        errors = call.get("errors") or []
        for i, raw in enumerate(call.get("raw", [])):
            lines.append(f"  attempt {i + 1}:")
            lines.append("  ```\n  " + raw.strip().replace("\n", "\n  ")[:1500] + "\n  ```")
            if i < len(errors):
                lines.append(f"  refused: {errors[i]}")  # D53: each attempt beside its own problem
        if call.get("error") and not errors:
            lines.append(f"  error: {call['error']}")
        for note in call.get("notes") or []:
            lines.append(f"  note: {note}")
    lines.append("\n### Engine")
    for record in event.records:
        text = format_engine_record(record)
        if text:
            lines.append(f"    {text}")
    if event.invariants:
        lines.append("\n**Invariants failed:** " + "; ".join(event.invariants))
    lines.append("\n### Notices")
    lines += [f"- {n['text']}" for n in event.notices] or ["- (none)"]
    lines.append(f"\n### Narration ({event.narration_source})\n\n{event.narration}\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
