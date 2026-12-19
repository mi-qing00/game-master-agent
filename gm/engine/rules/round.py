"""One round's working context. Minds (scores, beliefs, claims, moods) are in minds.py.

A `Round` collects what happens during one player message: structured log records (the engine's trace),
its chronicle (what happened in the world and who perceived it, D44), the dice lines for the player's screen
(rolls), NPC turns to queue and the lines spoken. Her screen's notices are read from the chronicle events she
witnessed, with the rolls placed among them (D53.10): one source for what happened to her.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from gm.core.dice import Dice
from gm.engine.models.world import (
    Manner,
    QueuedTurn,
    SocialState,
    SocialWorld,
)
from gm.engine.rules.chronicle import Chronicle, sentence


@dataclass
class Action:
    """One command as the world perceived it (only legal ones become actions)."""

    actor: str
    verb: str
    params: dict[str, Any]
    area: str | None
    targets: list[str] = field(default_factory=list)
    manner: Manner = Manner.CALM
    facts: list[str] = field(default_factory=list)
    shout: bool = False
    private: bool = False  # a conversation: outsiders see that it happens, not what is said

    def item(self) -> str | None:
        return self.params.get("item")


@dataclass
class Round:
    world: SocialWorld
    state: SocialState
    dice: Dice
    number: int
    records: list[dict[str, Any]] = field(default_factory=list)
    mechanics: list[dict[str, Any]] = field(default_factory=list)  # dice lines, each placed by chronicle seq
    queue: list[QueuedTurn] = field(default_factory=list)
    lines: list[dict[str, Any]] = field(default_factory=list)
    persuaded: set[str] = field(default_factory=set)
    persuaded_by: dict[str, set[str]] = field(default_factory=dict)  # listener -> speakers whose words landed
    # D54: who saw a deed aimed at them or done in anger and may want to judge it; what they saw is in the
    # chronicle, so this only says who gets a witness call.
    witnesses: set[str] = field(default_factory=set)
    rolls: list[int] = field(default_factory=list)
    rolled: dict[tuple[str, str], bool] = field(default_factory=dict)  # (speaker, listener) -> landed
    sink: Callable[[dict[str, Any]], None] | None = None
    chronicle: Chronicle = field(init=False)

    def __post_init__(self) -> None:
        from gm.engine.rules.scheduler import TurnScheduler  # the scheduler reads rounds; imported here, not at the top

        self.chronicle = Chronicle(self, listeners=[TurnScheduler()])

    def log(self, kind: str, **data: Any) -> None:
        record = {"kind": kind, "round": self.number, **data}
        self.records.append(record)
        if self.sink is not None:
            self.sink(record)

    def notice(self, kind: str, text: str) -> None:
        """A mechanical line for the player's screen (a roll): numbers, never world events, which are chronicle
        events instead. It is placed among her chronicle notices where it happened. Like every event it starts
        with a capital: names are stored mid-sentence ("the Chef handles the silver"), D48."""
        text = sentence(text)
        seq = len(self.state.chronicle) + len(self.chronicle.pending)
        self.mechanics.append({"kind": kind, "text": text, "seq": seq})
        self.log("notice", notice_kind=kind, text=text)

    @property
    def notices(self) -> list[dict[str, str]]:
        """The player's screen notices this round, in order (D53.10)."""
        from gm.engine.rules.chronicle import screen_notices

        return screen_notices(self)

    def name(self, who: str | None) -> str:
        if who is None:
            return "nobody"
        return self.world.name_of(who)

    def request(self, npc: str, why: str, detail: str, seq: int = 0) -> None:
        """Queue a turn (the TurnScheduler's only way to give one)."""
        if npc == self.world.player_id or not self.state.characters[npc].alive:
            return
        self.queue.append(QueuedTurn(npc=npc, why=why, detail=detail, since=self.number,  # type: ignore[arg-type]
                                     seq=seq))
