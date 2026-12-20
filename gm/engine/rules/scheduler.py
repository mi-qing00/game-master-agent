"""Who gets a turn, decided from what happens (D44): a chronicle listener.

A turn is a reason to act now, and every reason is an event in front of the NPC:

    said    the player spoke to it (or to the room, so everyone who heard may answer), or another NPC
            spoke to it by name                                         -> addressed
            an accusation about it was said in its hearing              -> reaction
    did     a deed aimed at it that asks for an answer (`reply`)        -> addressed
            a deed that alarms it                                       -> reaction

Nothing else gives a turn: a score crossing a line is a change inside the NPC, not something happening, and
no turn is carried into the next round (the NPC sees the line in its view the next time it acts). Each turn
carries the event's sequence number, so replies come in the order of what they answer. Aims are the other
source of turns, and the engine adds them per round (`aims_due`).
"""

from typing import TYPE_CHECKING

from gm.engine.models.world import ChronicleEvent, FactKind, Manner
from gm.engine.rules.minds import matches
from gm.engine.rules.round import Action

if TYPE_CHECKING:
    from gm.engine.rules.round import Round


class TurnScheduler:
    """Turns NPCs get from the chronicle's events."""

    def on_event(self, rnd: "Round", event: ChronicleEvent) -> None:
        if event.kind == "said":
            self._said(rnd, event)
        elif event.kind == "did":
            self._did(rnd, event)

    def _said(self, rnd: "Round", event: ChronicleEvent) -> None:
        world = rnd.world
        speaker = event.actor
        told = event.data.get("told", [])  # the people it was said to who heard it (D45)
        everyone = bool(event.data.get("everyone"))
        shout = bool(event.data.get("shout"))
        heard = [w for w, sense in event.witnesses.items() if sense == "full" and w != speaker]
        for listener in told:
            # D22: only those addressed answer; words to everyone call for answers only when she says them.
            # Overhearing is never a turn: the line is in the hearer's view the next time it acts.
            if speaker == world.player_id or not everyone:
                rnd.request(listener, "addressed", f"{rnd.name(speaker)} spoke to them", seq=event.seq)
        for fact in event.data.get("facts", []):
            accused = world.facts[fact].about
            if world.facts[fact].kind == FactKind.ACCUSATION and accused in heard:
                rnd.request(accused, "reaction", f"accused by {rnd.name(speaker)}", seq=event.seq)
        action = Action(actor=speaker or "", verb=world.rules.speech_command, params={}, area=event.area,
                        targets=told, manner=Manner(event.data.get("manner", "calm")),
                        facts=event.data.get("facts", []), shout=shout, private=True)
        self._alarms(rnd, event, action)

    def _did(self, rnd: "Round", event: ChronicleEvent) -> None:
        world = rnd.world
        command = event.data.get("command")
        definition = world.commands.get(command) if command else None
        if definition is None or event.actor is None:
            return
        if definition.reply:
            for target in event.targets:
                rnd.request(target, "addressed", event.text, seq=event.seq)
        action = Action(actor=event.actor, verb=command, params=event.data.get("params", {}), area=event.area,
                        targets=event.targets, manner=Manner(event.data.get("manner", "calm")))
        self._alarms(rnd, event, action)

    @staticmethod
    def _alarms(rnd: "Round", event: ChronicleEvent, action: Action) -> None:
        """A witness whose `alarming` list matches what it perceived in full reacts to it."""
        world = rnd.world
        for witness, sense in event.witnesses.items():
            if witness in (event.actor, world.player_id) or sense != "full":
                continue
            if any(matches(rnd, alarm, action, witness) for alarm in world.characters[witness].alarming):
                rnd.request(witness, "reaction", f"saw: {event.text}", seq=event.seq)
