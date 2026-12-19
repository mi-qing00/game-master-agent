"""What the engine hands a front end after a round: plain data, ready as JSON, with no idea how it is shown (D63).

The terminal prints it with colors and wrapping; a browser would render the same object. Telemetry (model calls,
engine verdicts, saves) is a separate stream, the live log (gm.core.live), and is never part of this view.
"""

from typing import Literal

from pydantic import BaseModel

GM_KINDS = ("clarify", "decline")  # the game master speaking: no story, no time passes


class Prose(BaseModel):
    kind: Literal["prose"] = "prose"
    text: str


class Line(BaseModel):
    """One spoken line, word for word (D25): who says it to whom, then the words."""

    kind: Literal["line"] = "line"
    speaker: str
    words: str


class Notice(BaseModel):
    """A mechanical note for the player: a roll, a refusal, a rule that fired."""

    text: str


class RoundView(BaseModel):
    round: int
    kind: Literal["story", "clarify", "decline"]
    narration_source: str  # model | fallback | clarify | decline
    passage: list[Prose | Line]
    notices: list[Notice]
    ending: str | None = None


def round_view(round_number: int, source: str, parts: list[tuple[str, object]], notices: list[dict[str, str]],
               ending: str | None) -> RoundView:
    """Build the view from the narrator's printable parts: ("prose", text) and ("line", (who, what))."""
    passage: list[Prose | Line] = []
    for kind, value in parts:
        if kind == "prose":
            passage.append(Prose(text=str(value)))
        else:
            speaker, words = value  # type: ignore[misc]
            passage.append(Line(speaker=speaker, words=words))
    return RoundView(round=round_number, kind=source if source in GM_KINDS else "story", narration_source=source,
                     passage=passage, notices=[Notice(text=n["text"]) for n in notices], ending=ending)
