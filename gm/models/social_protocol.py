"""Typed replies the models return in a social world. Validated before the engine sees them (C7).

Every name in a reply must come from the closed lists in that model's briefing; the loop checks
that and sends one retry with the problem, then falls back to the role's safe default.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from gm.models.social import Manner, Volume


class ReplyModel(BaseModel):
    """Base for model replies: an extra key the model adds (e.g. "attitudes") is ignored, not a failure.

    Unlike world files, a reply is proposed by a model; an unknown key changes nothing in the game, and
    refusing the whole reply over it cost an NPC its turn in play (scenario 1, D24)."""

    model_config = ConfigDict(extra="ignore")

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
        return {"id": data} if isinstance(data, str) else data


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
    facts: list[SaidFact] = Field(default_factory=list)
    persuade: bool = False
    manner: Manner | None = Field(default=None, description="The tone of this line; null: the message's manner.")
    basis: Literal["named", "answer", "continues", "room"] | None = Field(default=None, description=(
        "Why the line goes to `to` (D39): she names them; it answers what they just said to her; she goes on "
        "talking with whom she last spoke to; or she speaks up to the whole room. Checked against what she "
        "heard and said; null: not checked."))


class InterpreterReply(ReplyModel):
    """The player's message, read as at most one move plus one command (D8)."""

    kind: Literal["act", "question", "clarify", "decline"] = Field(
        description="act: the character does something. question: asks the game master. clarify: unclear, ask "
        "back. decline: nothing in the game can do it (attacks too: Red Riding Hood is unarmed).")
    intent: str = Field(default="", max_length=120)
    move: str | None = Field(default=None, description="Where to walk first: a person, fixture or room.")
    command: str | None = Field(default=None, description="A command from the menu, or null.")
    params: dict[str, Any] = Field(default_factory=dict)
    facts: list[SaidFact] = Field(default_factory=list, description="Facts the words convey, from FACTS YOU HOLD.")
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

    intent: str = Field(default="", max_length=120, description=(
        "What the character wants from this turn, in a few words. Private: no one in the story hears or sees "
        "it; it is logged so the agent's choice can be read beside what it did (D50)."))

    move: str | None = None
    command: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    words: str | None = Field(default=None, max_length=400)
    volume: Volume | None = Field(default=None, description="How loudly the words are said (D45); null: talk.")
    gesture: str | None = Field(default=None, max_length=120)
    facts: list[SaidFact] = Field(default_factory=list)
    persuade: bool = False
    manner: Manner = Manner.CALM
    beliefs: dict[str, Literal["believe", "doubt"]] = Field(default_factory=dict)
    judgments: list[Judgment] = Field(default_factory=list)


class WitnessReply(ReplyModel):
    """Batched judgments for witnesses who do not take a turn this round."""

    judgments: dict[str, list[Judgment]] = Field(default_factory=dict)
    beliefs: dict[str, dict[str, Literal["believe", "doubt"]]] = Field(default_factory=dict)


class ChoiceReply(ReplyModel):
    """The one-werewolf choice: which accusation the NPC believes."""

    believe: str
