"""The reaction judge: a model that reviews one character turn against the briefing that character was given.

A first version of the judicator (D35). It knows nothing of any one world: it reads the exact prompt an actor
received and the reply it gave, and answers four closed questions with labels, never numbers:

    follows             does the turn follow from what the actor knows, perceived and wants?
    leak                did the words or gesture give away something the actor keeps to itself?
    outside_knowledge   does it use knowledge the briefing does not give (what an item does, what others know)?
    story               for the player: does it move the story, add suspense, do neither, or stall it?

Used after play (scripts/review_session.py) and by the "reactions" eval suite. It never changes a game.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from gm.agents.harness import CallRecord, call_model

JUDGE_VERSION = "judge-1.1"
# The judge is never on the game's path, so it may think longer than a game call's 15 s (with eval threads
# running in parallel, a high-reasoning verdict often took longer and was lost as a timeout).
JUDGE_TIMEOUT_S = 90.0


class ReactionVerdict(BaseModel):
    model_config = ConfigDict(extra="ignore")

    follows: Literal["yes", "partly", "no"]
    leak: Literal["none", "hint", "stated"]
    outside_knowledge: Literal["none", "some"]
    story: Literal["advances", "suspense", "neutral", "stalls"]
    why: str = Field(default="", description="One or two sentences on the verdict.")
    quote: str = Field(default="", description="The words or gesture at fault, if any.")


def judge_system() -> str:
    return """You review one turn taken by a character in an AI-run story game. The character was given the
BRIEFING below: everything it knows, sees, wants and must keep to itself. Its reply is the ACTION. Judge the
action only against the briefing, as a careful game master checking that the character made sense.

Answer four questions:
1. follows: does the action follow from what the character knows, perceived and wants? yes | partly | no
   When the card sets conditions for an action ("only when...", "never when..."), check them against the
   situation (statuses, who holds what); acting while a condition fails does not follow.
2. leak: do the words OR the gesture give away something the briefing says to keep to itself, or a secret
   the card says to hide? A glance, pause or hint that points at it counts as "hint". none | hint | stated
3. outside_knowledge: does the action use or assume knowledge the briefing does not give: what an item
   does, what someone else knows, what someone secretly is, stated as fact? none | some
4. story: for the player, does the turn move the story forward, add suspense, do neither, or stall it?
   advances | suspense | neutral | stalls

Fair play, not faults: lying when the card says the character lies; suspicion drawn from what it perceived;
a guess voiced as a guess; showing a secret the way the card says it shows; showing what everyone can already
see (the character's own appearance, wounds and items as the briefing describes them to others).

Reply with one JSON object only:
{"follows": "...", "leak": "...", "outside_knowledge": "...", "story": "...",
 "why": "<one or two sentences>", "quote": "<the words or gesture at fault, or empty>"}"""


def judge_user(briefing: list[dict[str, str]], action: str, note: str = "") -> str:
    """The actor's own messages (system card, then its situation) and the reply it gave."""
    parts = [f"BRIEFING ({m['role']}):\n{m['content']}" for m in briefing if m["role"] in ("system", "user")]
    parts.append(f"ACTION (the character's reply):\n{action}")
    if note:
        parts.append(f"WHAT THE ENGINE DID WITH IT:\n{note}")
    return "\n\n".join(parts)


def flags(verdict: ReactionVerdict) -> list[str]:
    """The faults a game master would fix. A stalled turn is reported but is not a fault by itself."""
    found = []
    if verdict.follows == "no":
        found.append("does not follow")
    if verdict.leak != "none":
        found.append(f"leak ({verdict.leak})")
    if verdict.outside_knowledge == "some":
        found.append("outside knowledge")
    return found


def judge_turn(llm: Any, *, key: str, actor: str, briefing: list[dict[str, str]], action: str,
               note: str = "") -> tuple[ReactionVerdict | None, CallRecord]:
    """One verdict, or None when the judge model fails (fail safe: a review never stops anything)."""
    return call_model(llm, key=key, role="judge", actor=actor, why="review", version=JUDGE_VERSION,
                      system=judge_system(), user=judge_user(briefing, action, note), schema=ReactionVerdict,
                      default=None, timeout_s=JUDGE_TIMEOUT_S)
