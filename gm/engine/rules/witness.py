"""Who perceives what happens (D44): one policy object, consulted when an event is recorded.

The chronicle stamps an event's witnesses once, at the moment it happens, from this policy; nothing later
works them out again from the state. So the policy is the single place that decides what reaches whom, and
swapping it changes perception everywhere at once. Speech is decided by distance and volume (hearing.py, D45);
deeds and happenings by rooms.

    full     the witness perceives the event as it is (sees the deed, hears the words)
    partial  the witness perceives only its outside (two people talking quietly; a shot from another room)
"""

from typing import TYPE_CHECKING, Literal

from gm.engine.models.world import Volume
from gm.engine.rules.grid import area_of
from gm.engine.rules.hearing import Heard, audience

if TYPE_CHECKING:
    from gm.engine.rules.round import Round

Sense = Literal["full", "partial"]
Witnesses = dict[str, Sense]


class WitnessPolicy:
    """Perception in the Blood Moon Inn.

    - a deed: the actor and its targets; with a broadcast command, every watchful person in the room too
    - speech: whoever is in earshot of its volume (hearing.audience, D45)
    - a happening in a room (a world notice, a rule's visible outcome): everyone alive in the room
    - a loud happening: a sound for everyone alive in the other rooms
    """

    def _alive(self, rnd: "Round") -> list[str]:
        return [c for c, s in rnd.state.characters.items() if s.alive]

    def _in(self, rnd: "Round", area: str | None) -> list[str]:
        return [c for c in self._alive(rnd) if area_of(rnd.world, rnd.state, c) == area]

    def deed(self, rnd: "Round", actor: str, targets: list[str], area: str | None, broadcast: bool) -> Witnesses:
        seen = [actor, *targets]
        if broadcast:
            seen += [c for c in self._in(rnd, area) if rnd.world.characters[c].watchful]
        alive = set(self._alive(rnd))
        return {c: "full" for c in dict.fromkeys(seen) if c in alive}

    def speech(self, rnd: "Round", speaker: str, volume: Volume, named: list[str], everyone: bool) -> Heard:
        return audience(rnd.world, rnd.state, speaker, volume, named, everyone)

    def room(self, rnd: "Round", area: str | None, extra: list[str] | None = None) -> Witnesses:
        return {c: "full" for c in dict.fromkeys([*self._in(rnd, area), *(extra or [])])}

    def afar(self, rnd: "Round", area: str | None) -> Witnesses:
        return {c: "partial" for c in self._alive(rnd) if area_of(rnd.world, rnd.state, c) != area}

    def only(self, *who: str) -> Witnesses:
        return {c: "full" for c in who}
