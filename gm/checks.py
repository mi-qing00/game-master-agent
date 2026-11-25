"""Automatic consistency checks: is the narration true to the engine's record?

The engine's log is the evidence. Each check compares what the narrator wrote
with what actually happened, and reports turns where they disagree. These are
the failures playtests found by hand; now a script finds them.
"""

import re
from dataclasses import dataclass

from gm.models import Event, World

WEAPON_WORDS = re.compile(r"\b(sword|blade|steel)\b", re.IGNORECASE)
ENGINE_LABELS = ["clean miss", "near miss", "glancing hit", "solid hit", "perfect strike", "clumsy fumble", "Obtained:"]
HP_NUMBERS = re.compile(r"\b\d+\s*(?:hp|hit points|health)\b", re.IGNORECASE)
EPILOGUE_INPUT = "(epilogue)"


@dataclass
class Finding:
    turn: int
    check: str
    severity: str  # "error" = contradicts the record, "style" = breaks a narration rule
    detail: str


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("“", '"').replace("”", '"').replace("’", "'")).strip().lower()


def _without_speech(text: str) -> str:
    """Drop quoted speech: an NPC may mention a goblin or their own sword; that is not the narrator's claim."""
    return re.sub(r'"[^"]*"|\u201c[^\u201d]*\u201d', " ", text)


QUOTE = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')
MIN_QUOTE_WORDS = 3


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", _normalise(text)))


def invented_quotes(narration: str, said: list[str]) -> list[str]:
    """Quoted speech in the narration that nobody said: not the player's words, not a recorded NPC line.
    Short quotes (a name, a single word) are ignored. A quote may be any part of a real line."""
    allowed = [_words(s) for s in said if s]
    found = []
    for match in QUOTE.finditer(narration):
        quote = match.group(1) or match.group(2)
        words = _words(quote)
        if len(words.split()) < MIN_QUOTE_WORDS:
            continue
        if not any(words in a or a in words for a in allowed if a):
            found.append(quote.strip())
    return found


def check_event(world: World, event: Event) -> list[Finding]:
    if event.player_input == EPILOGUE_INPUT or not event.narration:
        return []
    turn, text = event.index + 1, event.narration
    prose = _without_speech(text)
    findings: list[Finding] = []

    states = [event.steps[-1].state_after] if event.steps else []
    wielding_before = event.observation.get("wielding", event.observation.get("equipped"))
    wielding_after = states[0].player.equipped if states else wielding_before
    armed = any(w not in (None, "bare hands") for w in (wielding_before, wielding_after))
    fighting = event.observation.get("mode") == "combat" or any(
        s.state_after.mode == "combat" or s.player.proposal.get("action") == "attack" for s in event.steps
    )
    match = WEAPON_WORDS.search(prose)
    if fighting and not armed and match:
        findings.append(Finding(turn, "weapon", "error",
                                f'narration mentions "{match.group(0)}" in a fight, but the player was bare-handed'))

    known = set(states[0].player.known) | set(states[0].player.heard_of) if states else {
        i["name"] for i in event.observation.get("nearby", [])} | set(event.observation.get("heard_of", {}))
    for name, definition in world.entities.items():
        if name in known:
            continue
        for label in {name, getattr(definition, "display_name", name)}:
            if re.search(rf"\b{re.escape(label)}\b", prose, re.IGNORECASE):
                findings.append(Finding(turn, "unseen entity", "error",
                                        f'narration names "{label}", which the player has not seen'))
                break

    for line in event.dialogue:
        if _normalise(line.line) not in _normalise(text):
            findings.append(Finding(turn, "npc quote", "style",
                                    f"{line.npc}'s recorded line is not quoted exactly in the narration"))

    for quote in invented_quotes(text, [event.player_input] + [d.line for d in event.dialogue]):
        findings.append(Finding(turn, "invented dialogue", "error",
                                f'narration quotes words nobody said: "{quote[:80]}"'))

    for label in ENGINE_LABELS:
        if label.lower() in text.lower():
            findings.append(Finding(turn, "engine wording", "style", f'narration copies the system label "{label}"'))

    if HP_NUMBERS.search(prose):
        findings.append(Finding(turn, "hidden numbers", "error",
                                f'narration states health as a number ("{HP_NUMBERS.search(prose).group(0)}")'))
    return findings


def check_session(world: World, events: list[Event]) -> list[Finding]:
    return [finding for event in events for finding in check_event(world, event)]


def report(findings: list[Finding], turns: int) -> str:
    errors = [f for f in findings if f.severity == "error"]
    style = [f for f in findings if f.severity == "style"]
    lines = [
        "# Narration consistency report",
        "",
        f"Turns checked: {turns} · contradictions: {len(errors)} · style issues: {len(style)}",
        "",
    ]
    if not findings:
        lines.append("No issues found.")
        return "\n".join(lines) + "\n"
    lines += ["| Turn | Check | Severity | Detail |", "| --- | --- | --- | --- |"]
    lines += [f"| {f.turn} | {f.check} | {f.severity} | {f.detail} |" for f in findings]
    return "\n".join(lines) + "\n"
