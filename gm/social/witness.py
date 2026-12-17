"""Who perceives what happens (D44): one policy object, consulted when an event is recorded.

The chronicle stamps an event's witnesses once, at the moment it happens, from this policy; nothing later
works them out again from the state. So the policy is the single place that decides what reaches whom, and
swapping it changes perception everywhere at once (the spatial hearing of D43.7 is a new policy, not edits
spread over speech, commands and effects).

    full     the witness perceives the event as it is (sees the deed, hears the words)
    partial  the witness perceives only its outside (two people talking quietly; a shot from another room)
"""

from typing import TYPE_CHECKING, Literal

from gm.social.grid import area_of

if TYPE_CHECKING:
    from gm.social.round import Round

Sense = Literal["full", "partial"]
Witnesses = dict[str, Sense]


class WitnessPolicy:
    """Perception as the Blood Moon Inn has had it since D16: rooms and conversations, not distance.

    - a deed: the actor and its targets; with a broadcast command, every watchful person in the room too
    - speech: the conversation's listeners in full; watchful people in the room see that it happens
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

    def speech(self, rnd: "Round", speaker: str, listeners: list[str], area: str | None) -> Witnesses:
        out: Witnesses = {speaker: "full", **{c: "full" for c in listeners}}
        for c in self._in(rnd, area):
            if c not in out and rnd.world.characters[c].watchful:
                out[c] = "partial"
        return out

    def room(self, rnd: "Round", area: str | None, extra: list[str] | None = None) -> Witnesses:
        return {c: "full" for c in dict.fromkeys([*self._in(rnd, area), *(extra or [])])}

    def afar(self, rnd: "Round", area: str | None) -> Witnesses:
        return {c: "partial" for c in self._alive(rnd) if area_of(rnd.world, rnd.state, c) != area}

    def only(self, *who: str) -> Witnesses:
        return {c: "full" for c in who}
