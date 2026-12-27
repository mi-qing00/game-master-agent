"""Typed replies the models return in a social world. Validated before the engine sees them (C7).

Every name in a reply must come from the closed lists in that model's briefing; the loop checks
that and sends one retry with the problem, then falls back to the role's safe default.
"""

from typing import Annotated, Any, ClassVar, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from gm.engine.models.world import Manner, Volume

EVERYONE = "everyone"  # the "to" of a line for the whole room


class ReplyModel(BaseModel):
    """Base for model replies: an extra key the model adds (e.g. "attitudes") is ignored, not a failure.

    Unlike world files, a reply is proposed by a model; an unknown key changes nothing in the game, and
    refusing the whole reply over it cost an NPC its turn in play (scenario 1, D24)."""

    model_config = ConfigDict(extra="ignore")

    # D53: fields the engine never acts on (a private intent, a gesture's length) are trimmed when too long,
    # not refused: refusing them spent the one retry, and sometimes the turn, on something cosmetic.
    TRIM: ClassVar[dict[str, int]] = {}
    _trimmed: list[str] = PrivateAttr(default_factory=list)

    @property
    def trimmed(self) -> list[str]:
        """The cosmetic fields cut to length, for the call record."""
        return list(self._trimmed)

    @model_validator(mode="after")
    def _trim_cosmetic(self) -> "ReplyModel":
        for name, limit in self.TRIM.items():
            text = getattr(self, name)
            if isinstance(text, str) and len(text) > limit:
                cut = text[:limit - 1]
                cut = cut.rsplit(" ", 1)[0] if " " in cut else cut
                object.__setattr__(self, name, cut.rstrip(" ,;:") + "…")
                self._trimmed.append(name)
        return self

    @model_validator(mode="before")
    @classmethod
    def _null_means_empty(cls, data: Any) -> Any:
        """`"params": null` from a model means empty, not a broken reply (it cost a retry in play)."""
        if not isinstance(data, dict):
            return data
        listy = {name for name, f in cls.model_fields.items() if f.default_factory is not None}
        return {k: v for k, v in data.items() if not (v is None and k in listy)}


class SaidFact(ReplyModel):
    """A fact a speaker says, with the exact words of its line that say it (D23).

    The engine keeps the fact only if the quote is really in the words: model proposes, engine checks. This
    works for any world and language with no word lists; how well models choose is measured by the evals."""

    id: str
    quote: str = Field(default="", description="The exact words of the line that state the fact.")

    @model_validator(mode="before")
    @classmethod
    def _bare_id(cls, data: Any) -> Any:
        """A bare id, or a null quote, is a fact with no quote."""
        if isinstance(data, str):
            return {"id": data}
        if isinstance(data, dict) and data.get("quote", "") is None:
            return {**data, "quote": ""}
        return data


def _quoted(facts: list[SaidFact]) -> list[SaidFact]:
    """A fact listed with no quote states nothing (D23), so it is dropped, not sent back."""
    return [f for f in facts if f.quote.strip()]


SaidFacts = Annotated[list[SaidFact], AfterValidator(_quoted)]


def fact_ids(facts: list[SaidFact]) -> list[str]:
    return [f.id for f in facts]


class SpokenLine(ReplyModel):
    """Something the player says aloud to someone (D21, D28). A message may hold several, to different people,
    alongside any deed. Each line has its own tone (D30): a threat beside a harmless deed is still a threat."""

    to: list[str] | str = Field(default_factory=list, description=(
        "Character ids, or \"everyone\" (everyone who hears it). Empty: whoever she is talking with."))
    volume: Volume | None = Field(default=None, description=(
        "whisper, talk or shout (D45); null: talk, or shout when it goes to everyone."))
    words: str
    facts: SaidFacts = Field(default_factory=list)
    persuade: bool = False
    manner: Manner | None = Field(default=None, description="The tone of this line; null: the message's manner.")
    basis: Literal["named", "answer", "continues", "room"] | None = Field(default=None, description=(
        "Why the line goes to `to` (D39): she names them; it answers what they just said to her; she goes on "
        "talking with whom she last spoke to; or she speaks up to the whole room. Checked against what she "
        "heard and said; null: not checked."))

    @model_validator(mode="after")
    def _room_is_everyone(self) -> "SpokenLine":
        """Named people are not the whole room: the names stand and the basis goes, with no retry."""
        names = [n for n in (self.to if isinstance(self.to, list) else [self.to]) if n]
        if self.basis == "room" and names and names != [EVERYONE]:
            self.basis = None
        return self


class InterpreterReply(ReplyModel):
    """The player's message, read as at most one move plus one command (D8)."""

    TRIM: ClassVar[dict[str, int]] = {"intent": 120}

    kind: Literal["act", "question", "clarify", "decline"] = Field(
        description="act: the character does something. question: asks the game master. clarify: unclear, ask "
        "back. decline: nothing in the game can do it (attacks too: Red Riding Hood is unarmed).")
    intent: str = Field(default="", description="A few words; cut to 120 characters when longer (D53).")
    move: str | None = Field(default=None, description="Where to walk first: a person, fixture or room.")
    command: str | None = Field(default=None, description="A command from the menu, or null.")
    params: dict[str, Any] = Field(default_factory=dict)
    facts: SaidFacts = Field(default_factory=list, description="Facts the words convey, from FACTS YOU HOLD.")
    persuade: bool = False
    lines: list[SpokenLine] = Field(default_factory=list, description=(
        "Everything she says aloud, one entry per person or group addressed, in order; with or without a deed."))
    manner: Manner = Field(default=Manner.CALM, description=(
        "The tone of the deed, or of the move or declined attempt when there is no deed (D30)."))
    question: str | None = Field(default=None, max_length=200, description="For clarify: one short question.")
    reason: str | None = Field(default=None, max_length=160, description="For decline: what cannot happen.")


class Judgment(ReplyModel):
    category: str
    toward: str


class NpcReply(ReplyModel):
    """One NPC's turn: an optional move, at most one command, its line, and its verdicts (D6, D9)."""

    TRIM: ClassVar[dict[str, int]] = {"intent": 120, "gesture": 160}

    intent: str = Field(default="", description=(
        "What the character wants from this turn, in a few words. Private: no one in the story hears or sees "
        "it; it is logged so the agent's choice can be read beside what it did (D50). Cut to 120 characters "
        "when longer (D53)."))

    move: str | None = None
    command: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    words: str | None = Field(default=None, max_length=400)
    to: list[str] | str | None = Field(default=None, description=(
        "Whom the words are said to: character ids, or \"everyone\" (D53: the one way an NPC speaks). Null: "
        "the engine's default listener, which the briefing names."))
    volume: Volume | None = Field(default=None, description="How loudly the words are said (D45); null: talk.")
    gesture: str | None = Field(default=None, description="Cut to 160 characters when longer (D53).")
    facts: SaidFacts = Field(default_factory=list)
    persuade: bool = False
    manner: Manner = Manner.CALM
    beliefs: dict[str, Literal["believe", "doubt"]] = Field(default_factory=dict)
    judgments: list[Judgment] = Field(default_factory=list)


class WitnessReply(ReplyModel):
    """One character's judgments when it perceived something but takes no turn (D54): its own call."""

    beliefs: dict[str, Literal["believe", "doubt"]] = Field(default_factory=dict)
    judgments: list[Judgment] = Field(default_factory=list)
