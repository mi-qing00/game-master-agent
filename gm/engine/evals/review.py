"""Review a played session's NPC turns with the reaction judge (D35).

Each logged round is replayed from its recorded replies and dice, which rebuilds the exact prompt every NPC
received (CallRecord.messages); the judge then reads that prompt and the NPC's reply. A round that no longer
replays identically (the code changed since it was played) is reviewed anyway and marked `replay differs`,
because its prompts are today's, not the ones the NPC saw.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from gm.agents.harness import CallRecord, RecordedClient, parallel
from gm.core.dice import Dice
from gm.engine.evals.judge import ReactionVerdict, flags, judge_turn
from gm.engine.models.world import SocialEvent, SocialWorld
from gm.engine.session.loop import SocialLoop, recorded_replies, replay_round


@dataclass
class NpcTurn:
    round: int
    npc: str
    why: str
    briefing: list[dict[str, str]]
    reply: str
    note: str
    identical: bool = True
    verdict: ReactionVerdict | None = None
    flags: list[str] = field(default_factory=list)


def engine_note(records: list[dict[str, Any]], npc: str) -> str:
    """What the engine did with an NPC's reply, from the round records (who heard it, what was refused)."""
    out = []
    for r in records:
        if r.get("kind") == "verdict" and r.get("actor") == npc:
            heard = r.get("effects", {}).get("listeners")
            out.append(f"{r['command']} {'done' if r['ok'] else 'refused: ' + r['message']}"
                       + (f", heard by {heard}" if heard else ""))
        elif r.get("kind") in ("words_withheld", "no_audience", "facts_dropped") and npc in (r.get("npc"),
                                                                                         r.get("speaker")):
            out.append(r["kind"])
    return "; ".join(out)


class CannotReview(Exception):
    """A logged round that today's world cannot replay (it was played on another world version)."""


def npc_turns(world: SocialWorld, event: SocialEvent) -> list[NpcTurn]:
    """The NPC turns of one logged round, with the prompts rebuilt by replaying it."""
    played_on = event.state_before.world_version
    if played_on != world.world_version:
        raise CannotReview(f"round {event.round} was played on world version {played_on}, "
                           f"this world is version {world.world_version}")
    identical = not replay_round(world, event)
    loop = SocialLoop(world, event.state_before.model_copy(deep=True), RecordedClient(recorded_replies(event)),
                      dice=Dice(scripted=event.dice))
    outcome = loop.run_round(event.player_input)
    turns = []
    for call in outcome.calls:
        # NPC turns only: the witness and one-werewolf calls share the npc role but are not a character's turn.
        if ":npc:" not in call.key or call.outcome not in ("ok", "retried") or not call.raw:
            continue
        turns.append(NpcTurn(round=event.round, npc=call.actor, why=call.why, briefing=call.messages[:2],
                             reply=call.raw[-1], note=engine_note(outcome.event.records, call.actor),
                             identical=identical))
    return turns


def judge_turns(llm: Any, turns: list[NpcTurn]) -> list[CallRecord]:
    """Judge every turn in parallel; fill in verdict and flags. Returns the judge call records."""
    def job(turn: NpcTurn):
        return lambda: judge_turn(llm, key=f"review:r{turn.round}:{turn.npc}", actor=turn.npc,
                                  briefing=turn.briefing, action=turn.reply, note=turn.note)

    results = parallel([job(t) for t in turns])
    for turn, (verdict, _) in zip(turns, results, strict=True):
        turn.verdict = verdict
        turn.flags = flags(verdict) if verdict else ["judge failed"]
    return [record for _, record in results]


def report(turns: list[NpcTurn]) -> str:
    """The review as markdown: one block per NPC turn, faults first in each line."""
    lines = ["# NPC reaction review", ""]
    flagged = sum(1 for t in turns if t.flags)
    lines.append(f"{len(turns)} NPC turns, {flagged} flagged.")
    for t in turns:
        v = t.verdict
        mark = "FLAG " + ", ".join(t.flags) if t.flags else "ok"
        kind, _, detail = t.why.partition(": ")
        lines += ["", f"## Round {t.round}: {t.npc} ({kind}) - {mark}"]
        if detail:
            lines.append(f"- why it acted: {detail}")
        if not t.identical:
            lines.append("_replay differs: these are today's prompts, not the ones played_")
        lines.append(f"- reply: `{t.reply[:400]}`")
        if t.note:
            lines.append(f"- engine: {t.note}")
        if v:
            lines.append(f"- follows {v.follows}, leak {v.leak}, outside knowledge {v.outside_knowledge}, "
                         f"story {v.story}")
            lines.append(f"- why: {v.why}" + (f" (quote: \"{v.quote}\")" if v.quote else ""))
    return "\n".join(lines) + "\n"
