"""The chronicle: everything that happened, in order, and who perceived it (D44).

    engine (speech, commands, effects, rules, endings)
        |  record(kind, text, witnesses=policy.x(...), **data)
        v
    Chronicle ---- notifies ----> listeners (TurnScheduler: who gets a turn; more can subscribe)
        |
        +-- pending: this round's events      --commit-->  state.chronicle (rounds kept)
        |
        v
    ChronicleView(observer, config) ----> narrator, NPC prompts, the interpreter's recap, the player's screen

One source of truth replaces character memory strings, per-round perception lists and world notices. Each
event's witnesses are stamped by the WitnessPolicy when it is recorded and never derived again, so a view
can only show an observer what they perceived then. Beliefs, hidden statuses, rule ids and whether a fact
is true never enter an event's text: those stay in the engine's own records.

The chronicle closes at the ending: nothing more happens in the world, so later effects of the same deed
(an appraisal that would raise a rifle) leave no event. The ending event itself and the last words said
with the deed that ended the night are still recorded (D37).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from gm.engine.models.world import ChronicleEvent
from gm.engine.rules.witness import Sense, Witnesses, WitnessPolicy

if TYPE_CHECKING:
    from gm.engine.rules.round import Round

Importance = Literal["low", "normal", "high"]
RANK: dict[str, int] = {"low": 0, "normal": 1, "high": 2}
Kind = Literal["said", "did", "refused", "rule", "notice", "inspected", "ending", "seed"]


class ChronicleListener(Protocol):
    """Anything that reacts to events as they are recorded (Observer)."""

    def on_event(self, rnd: "Round", event: ChronicleEvent) -> None: ...


class Chronicle:
    """The current round's side of the chronicle: records events, notifies listeners, commits at the end."""

    def __init__(self, rnd: "Round", policy: WitnessPolicy | None = None,
                 listeners: list[ChronicleListener] | None = None) -> None:
        self._rnd = rnd
        self.policy = policy or WitnessPolicy()
        self.listeners: list[ChronicleListener] = list(listeners or [])
        self.pending: list[ChronicleEvent] = []
        self.closed = False

    def subscribe(self, listener: ChronicleListener) -> None:
        self.listeners.append(listener)

    def record(self, kind: Kind, text: str, *, witnesses: Witnesses, actor: str | None = None,
               targets: list[str] | None = None, area: str | None = None, partial: str | None = None,
               importance: Importance = "normal", after_ending: bool = False, **data: Any) -> ChronicleEvent | None:
        """Add one event. Returns None when the chronicle is closed (after the ending) and the event is not one
        of the few still allowed (`after_ending`)."""
        rnd = self._rnd
        if self.closed and not after_ending:
            rnd.log("chronicle_closed", event_kind=kind, text=text)
            return None
        event = ChronicleEvent(
            seq=len(rnd.state.chronicle) + len(self.pending), round=rnd.number, kind=kind, actor=actor,
            targets=list(targets or []), area=area, text=sentence(text), partial=sentence(partial) if partial else None,
            witnesses=dict(witnesses),
            importance=importance, data=data)
        self.pending.append(event)
        rnd.log("chronicle", seq=event.seq, event_kind=kind, actor=actor, text=text,
                witnesses={w: s for w, s in event.witnesses.items()})
        if kind == "ending":
            self.closed = True
        for listener in self.listeners:
            listener.on_event(rnd, event)
        return event

    def tell(self, observer: str, text: str, importance: Importance = "normal") -> ChronicleEvent | None:
        """Something only `observer` perceived, given as text: eval and test set-ups, where the scene before the
        moment under test is described rather than played."""
        return self.record("notice", text, witnesses=self.policy.only(observer), importance=importance)

    def commit(self) -> None:
        """Keep this round's events: they become part of the state (called once the round is kept)."""
        self._rnd.state.chronicle.extend(self.pending)
        self.pending = []

    def events(self) -> list[ChronicleEvent]:
        """Every event so far: rounds kept, then this round's."""
        return [*self._rnd.state.chronicle, *self.pending]


def sentence(text: str) -> str:
    """Event text always starts with a capital: names are stored as they read mid-sentence, "the Innkeeper"
    (D43.6, D48)."""
    return text[:1].upper() + text[1:]


# ====================================================================== views


@dataclass(frozen=True)
class ViewConfig:
    """What one consumer sees of the chronicle (Strategy). `earlier_rounds` past rounds in full, and before
    those only events at least `older` important; `now` includes the current round."""

    now: bool = True
    earlier_rounds: int = 0
    older: Importance | None = None
    kinds: frozenset[str] | None = None
    limit: int | None = None


NARRATOR_VIEW = ViewConfig()
"""This round, everything the player perceived."""
NPC_NOW = ViewConfig()
"""This round, for an NPC's prompt."""
NPC_EARLIER = ViewConfig(now=False, earlier_rounds=2, older="high", limit=12)
"""Before this round: the last two rounds in full, then only what mattered most."""
PLAYER_SCREEN = ViewConfig(kinds=frozenset({"notice", "refused"}))
"""This round, the plain notices the player perceived (an item changing hands, a sound from afar, words that
did not carry) and her own refusals: what her screen lists under the passage (D53.10)."""


class ChronicleView:
    """The chronicle as one observer perceived it."""

    def __init__(self, observer: str, config: ViewConfig = NARRATOR_VIEW) -> None:
        self.observer = observer
        self.config = config

    def events(self, rnd: "Round") -> list[tuple[ChronicleEvent, Sense]]:
        c = self.config
        out: list[tuple[ChronicleEvent, Sense]] = []
        for event in rnd.chronicle.events():
            sense = event.witnesses.get(self.observer)
            if sense is None or (sense == "partial" and not event.partial):
                continue
            if c.kinds is not None and event.kind not in c.kinds:
                continue
            if event.round == rnd.number:
                keep = c.now
            elif rnd.number - event.round <= c.earlier_rounds:
                keep = True
            else:
                keep = c.older is not None and RANK[event.importance] >= RANK[c.older]
            if keep:
                out.append((event, sense))
        return out[-c.limit:] if c.limit else out

    def texts(self, rnd: "Round", dated: bool = False) -> list[str]:
        return [render(event, sense, dated) for event, sense in self.events(rnd)]


def screen_notices(rnd: "Round") -> list[dict[str, str]]:
    """The player's notices this round (D53.10): the chronicle events her screen lists, read from her view, with
    the round's dice lines placed where they happened. A refusal reads "Not done: <the engine's reason>"."""
    player = rnd.world.player_id
    placed: list[tuple[int, int, dict[str, str]]] = []
    for event, sense in ChronicleView(player, PLAYER_SCREEN).events(rnd):
        if event.kind == "refused":
            if event.actor != player:
                continue
            text = sentence(f"Not done: {event.data.get('message') or render(event, sense)}")
            placed.append((event.seq, 1, {"kind": "refusal", "text": text}))
        else:
            placed.append((event.seq, 1, {"kind": "notice", "text": render(event, sense)}))
    placed += [(m["seq"], 0, {"kind": m["kind"], "text": m["text"]}) for m in rnd.mechanics]
    return [notice for _, _, notice in sorted(placed, key=lambda p: (p[0], p[1]))]


def render(event: ChronicleEvent, sense: Sense, dated: bool = False) -> str:
    """One event as a line of memory: what the observer perceived, never more."""
    text = event.text if sense == "full" else (event.partial or "")
    if not dated:
        return text
    return f"(round {event.round}) {text}" if event.round else f"(before the night began) {text}"


def perceived(events: list[ChronicleEvent], observer: str) -> list[str]:
    """Everything `observer` perceived in these events, as text: for tests, tools and reports that read a
    saved session rather than a running round."""
    out = []
    for event in events:
        sense = event.witnesses.get(observer)
        if sense == "full" or (sense == "partial" and event.partial):
            out.append(render(event, sense))
    return out
