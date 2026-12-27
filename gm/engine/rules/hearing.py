"""Hearing: who hears a line, from where people stand and how loudly it is said (D45).

Two things that used to be one are kept apart:

    who is being talked to   the people a line names (they owe an answer, and only they are persuaded)
    who hears it             everyone within earshot of its volume (they remember it and judge its claims)

    volume    heard word for word                          others perceive
    ───────   ──────────────────────────────────────────   ───────────────────────────────────────────
    whisper   only the people addressed, next to the       watchful people in the room: "X whispers to Y"
              speaker (`tiles` 1, `addressed_only`)
    talk      anyone in the room within `tiles` (3)        watchful people further off: "X talks with Y"
    shout     the whole room                               the other rooms: "Someone shouts in the hall"

The numbers and the words live in world data (`rules.hearing`), so a bigger map or a noisier inn is data.
Everything here is a function of the state passed in, so a reply check can ask "who would hear this after
the walk?" on a scratch copy (engine.dry_run) and get the same answer the engine will give.

Talking *with* someone is not stored anywhere: it is the latest exchange in the chronicle (`talking_with`),
so it cannot drift from what was said, and two exchanges never merge into one group.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from gm.engine.models.protocol import EVERYONE
from gm.engine.models.world import SocialState, SocialWorld, Volume
from gm.engine.rules.grid import area_of

if TYPE_CHECKING:
    from gm.engine.rules.round import Round



def is_everyone(to: object) -> bool:
    return to == EVERYONE or to == [EVERYONE]


def volume_of(raw: object, to: object) -> Volume:
    """The volume a line is said at: as chosen, else talk, or shout when it goes to everyone (a call to the
    whole room is a shout unless the speaker says otherwise)."""
    if raw:
        return Volume(str(raw))
    return Volume.SHOUT if is_everyone(to) else Volume.TALK


def steps(a: tuple[int, int], b: tuple[int, int]) -> int:
    """Tiles between two positions, a diagonal counting as one (D41)."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


@dataclass
class Heard:
    """Who perceives one line. `witnesses` maps each person to full (the words) or partial (only that it was
    said); `addressed` are the people named who hear it; `unheard` the people named who do not."""

    witnesses: dict[str, str] = field(default_factory=dict)
    addressed: list[str] = field(default_factory=list)
    unheard: list[str] = field(default_factory=list)

    @property
    def hearers(self) -> list[str]:
        return [w for w, sense in self.witnesses.items() if sense == "full"]


def audience(world: SocialWorld, state: SocialState, speaker: str, volume: Volume,
             named: list[str] | None, everyone: bool = False) -> Heard:
    """Who hears `speaker` at `volume`. `named` are the people addressed; with `everyone`, the line is
    addressed to whoever hears it."""
    earshot = world.rules.hearing[volume]
    here = area_of(world, state, speaker)
    origin = state.characters[speaker].pos
    heard = Heard(witnesses={speaker: "full"})
    # Someone named in another room is not a hearing question: speech there is refused (same_area).
    named = [n for n in (named or []) if n != speaker and n in state.characters
             and area_of(world, state, n) == here]
    for person, who in state.characters.items():
        if person == speaker or not who.alive:
            continue
        if area_of(world, state, person) != here:
            if earshot.other_rooms:
                heard.witnesses[person] = "partial"
            continue
        within = earshot.tiles is None or steps(origin, who.pos) <= earshot.tiles
        meant = everyone or person in named
        if within and (meant or not earshot.addressed_only):
            heard.witnesses[person] = "full"
        elif earshot.seen_by_watchful and world.characters[person].watchful:
            heard.witnesses[person] = "partial"
    full = set(heard.hearers)
    if everyone:
        heard.addressed = [p for p in heard.hearers if p != speaker]
    else:
        heard.addressed = [n for n in named if n in full]
        heard.unheard = [n for n in named if n not in full]
    return heard


def partial_text(world: SocialWorld, state: SocialState, volume: Volume, speaker_name: str,
                 addressed_names: list[str], area: str | None) -> str | None:
    """What a partial witness perceives. One text per line: a whisper or quiet talk is seen in the room, a
    shout is heard from the other rooms, never both (data decides which a volume has)."""
    earshot = world.rules.hearing[volume]
    template = earshot.seen_by_watchful or earshot.other_rooms
    if template is None:
        return None
    return template.format(speaker=speaker_name, addressed=", ".join(addressed_names) or "no one",
                           area=area or "next room")


def talking_with(rnd: "Round", who: str) -> list[str]:
    """The people `who` is talking with: the other side of its latest exchange in the chronicle (it named
    them and they heard, or they named it and it heard), within `rules.engagement_rounds`, still alive and in
    the same room. Empty when there is none."""
    world, state = rnd.world, rnd.state
    since = rnd.number - world.rules.engagement_rounds
    here = area_of(world, state, who)
    for event in reversed(rnd.chronicle.events()):
        if event.round < since:
            break
        if event.kind != "said" or event.actor is None:
            continue
        told = event.data.get("told", [])
        if event.actor == who:
            partners = list(told)
        elif who in told:
            partners = [event.actor]
        else:
            continue
        return [p for p in partners if p in state.characters and state.characters[p].alive
                and area_of(world, state, p) == here]
    return []
