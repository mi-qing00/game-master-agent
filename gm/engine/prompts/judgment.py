"""One character's mind as it is shown whenever it judges (D54).

A character judges what it heard and saw in two places: inside its own turn, and in a witness call when it
perceived something but got no turn. Both read the same view, built here, so a verdict rests on the same
knowledge, memory and claims wherever it is made:

    JudgmentView(rnd, npc)
        .mind_lines()     attitudes, feelings, what it knows (with how it learned it), doubts, claims to judge
        .memory_lines()   what it perceived this round and earlier tonight (its own view of the chronicle)
        .problems(reply)  a verdict for every claim, judgments only from its own table
    JUDGING_RULES, judgment_table(), card_lines()   the same words in both system prompts

A claim that would make the character believe two different accusations says so in its row ("conflicts
with"), so the one-werewolf choice is made while judging, from everything the character knows, instead of in a
separate call after the contradiction is already in the state.
"""

import json
from typing import Any

from gm.engine.models.world import Belief, FactKind, SocialWorld
from gm.engine.prompts.views import claim_row, facts_held
from gm.engine.rules.chronicle import NPC_EARLIER, NPC_NOW, ChronicleView
from gm.engine.rules.minds import accusation_support, label, moods_of, pending_claims
from gm.engine.rules.round import Round

JUDGING_RULES = """\
- Judge every claim in CLAIMS TO JUDGE: believe or doubt, from your knowledge, your attitude toward the
  speaker and how believable it sounds. From someone you are cooperative toward, believe a claim unless it
  contradicts what you know. An accusation with no evidence given and nothing you already know behind it
  deserves doubt, unless you trust the speaker.
- There is only one werewolf. A claim marked "conflicts with" accuses someone else than an accusation you
  already believe: believing it means letting go of that one.
- Make a judgment only when one clearly applies, and only from WHAT YOU KNOW or what you perceived; most
  of the time none does. Never judge from a guess about what someone secretly is.
- "beliefs" keys are claim ids from CLAIMS TO JUDGE only (like "c12"), never fact ids."""


def judgment_table(world: SocialWorld, npc: str) -> str:
    """The NPC's own judgment categories with what each means, or (none)."""
    table = [a for a in world.characters[npc].appraisal if a.detector.value == "judgment"]
    return "\n".join(f"- {a.category}: {a.note}" for a in table) or "(none)"


def card_lines(world: SocialWorld, npc: str) -> list[str]:
    """The part of the card that shapes a judgment: goal, secret, temperament, and how it treats people."""
    card = world.characters[npc].card
    if card is None:
        return []
    return [f"Goal: {card.goal}", f"Secret: {card.secret or '(none)'}", f"Temperament: {card.temperament}",
            "How you treat someone, by your attitude toward them:",
            *[f"- {k}: {v}" for k, v in card.behaviour.items()]]


def source_words(rnd: Round, belief: Belief) -> str:
    """How a belief was learned, in the briefing's words."""
    return {"self": "you know it", "seen": "you saw it", "inspect": "you saw it",
            "rule": "you worked it out"}.get(belief.source, f"told by {rnd.name(belief.source)}")


class JudgmentView:
    """What one character judges from: built fresh for each call from the state and its chronicle view."""

    def __init__(self, rnd: Round, npc: str) -> None:
        self.rnd = rnd
        self.npc = npc

    # ------------------------------------------------------------------ the briefing

    def mind_lines(self) -> list[str]:
        rnd, npc = self.rnd, self.npc
        world, state = rnd.world, rnd.state
        me = state.characters[npc]
        attitudes = {o: label(world, state, npc, o) for o in me.scores if state.characters[o].alive}
        told = [{"id": f, "text": world.facts[f].text, "source": source_words(rnd, b)}
                for f, b in me.beliefs.items() if b.stance == "believed" and world.facts[f].kind == FactKind.ACCUSATION]
        doubted = [world.facts[f].text for f, b in me.beliefs.items() if b.stance == "doubted"]
        claims = self.claims()
        return [
            "YOUR ATTITUDES: " + json.dumps(attitudes),
            *[f"YOU FEEL: {world.rules.moods[m].feeling}" for m in moods_of(rnd, npc)],
            "WHAT YOU KNOW: " + json.dumps(facts_held(rnd, npc) + told),
            *([f"YOU DOUBT: {json.dumps(doubted)}"] if doubted else []),
            "CLAIMS TO JUDGE (give each id a verdict in beliefs): " + (json.dumps(claims) if claims else "(none)"),
        ]

    def memory_lines(self) -> list[str]:
        # D44: both from the character's own view of the chronicle: only what it witnessed, when it happened.
        return ["THIS ROUND YOU PERCEIVED: " + json.dumps(ChronicleView(self.npc, NPC_NOW).texts(self.rnd)),
                "EARLIER TONIGHT: " + json.dumps(ChronicleView(self.npc, NPC_EARLIER).texts(self.rnd, dated=True))]

    def claims(self) -> list[dict[str, Any]]:
        rnd, npc = self.rnd, self.npc
        world, state = rnd.world, rnd.state
        rows = []
        for claim in pending_claims(state, npc):
            row = claim_row(rnd, npc, claim)
            conflicts = self.conflicts(claim.fact)
            if conflicts:
                row["conflicts with"] = conflicts
            if npc in rnd.persuaded:
                row["note"] = "These words sound very believable to you."
            elif label(world, state, npc, claim.speaker) == "cooperative":
                row["note"] = "You trust the one who said it."
            rows.append(row)
        return rows

    def conflicts(self, fact: str) -> list[dict[str, str]]:
        """The accusations already believed that this one would replace (one werewolf), and why each is held."""
        rnd, npc = self.rnd, self.npc
        world, state = rnd.world, rnd.state
        definition = world.facts[fact]
        if definition.kind != FactKind.ACCUSATION:
            return []
        out = []
        for other, belief in state.characters[npc].beliefs.items():
            d = world.facts[other]
            if belief.stance != "believed" or d.kind != FactKind.ACCUSATION or d.about == definition.about:
                continue
            strong, speakers = accusation_support(rnd, npc, other)
            why = "your own evidence" if strong else ", ".join(
                f"{rnd.name(s)} said it (you are {label(world, state, npc, s)} toward them)" for s in sorted(speakers))
            out.append({"you believe": d.text, "because": why or source_words(rnd, belief)})
        return out

    # ------------------------------------------------------------------ the reply check

    def problems(self, reply) -> list[str]:
        """A verdict for every pending claim; judgments only from the character's own table."""
        rnd, npc = self.rnd, self.npc
        found = []
        unjudged = [c.id for c in pending_claims(rnd.state, npc) if c.id not in reply.beliefs]
        if unjudged:
            found.append(f"beliefs must give a verdict (believe or doubt) for every claim; missing {unjudged}")
        categories = {a.category for a in rnd.world.characters[npc].appraisal if a.detector.value == "judgment"}
        bad = [j.category for j in reply.judgments if j.category not in categories]
        if bad:
            found.append(f"judgments {bad} are not yours ({sorted(categories) or 'none'})")
        return found
