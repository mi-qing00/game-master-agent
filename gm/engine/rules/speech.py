"""Speech: one line said aloud (D45).

Who hears it is decided by distance and volume (hearing.py): everyone in earshot remembers the words and
judges their claims; only the people it names, and who hear it, are persuaded and owe an answer (the
TurnScheduler's decision, D44). A guarded fact stays unsaid while anyone who would hear it is someone the
speaker would not tell, so a secret is a matter of who stands close, and a whisper can keep it.
"""

from typing import TYPE_CHECKING

from gm.engine.models.world import FactKind
from gm.engine.rules.grid import area_of
from gm.engine.rules.hearing import EVERYONE, is_everyone, partial_text, volume_of
from gm.engine.rules.leaks import mentions
from gm.engine.rules.minds import add_claim, believes, calm, in_mood, label, persuasion_roll
from gm.engine.rules.round import Round

if TYPE_CHECKING:
    from gm.engine.rules.primitives import Ctx

__all__ = ["EVERYONE", "WITHHELD", "guarded", "is_everyone", "may_tell", "shareable", "speak", "spoken_guarded"]


def shareable(rnd: Round, speaker: str, fact: str) -> bool:
    """A speaker can share what it believes; any accusation can be voiced, even as a guess (C3)."""
    if fact not in rnd.world.facts:
        return False
    return rnd.world.facts[fact].kind == FactKind.ACCUSATION or believes(rnd.state, speaker, fact)


def guarded(rnd: Round, speaker: str, fact: str, hearers: list[str]) -> bool:
    """A guarded fact stays unsaid unless every one who would hear it is someone the speaker would tell: it
    feels right toward them, or they persuaded it this round (brief: "only when cooperative toward the asker,
    or persuaded"; D19). Who would hear it is everyone in earshot, not only the people named (D45)."""
    allowed = rnd.world.characters[speaker].guarded.get(fact)
    if allowed is None:
        return False
    if in_mood(rnd, speaker, keeps_guarded=True):
        return True  # D40: a frightened innkeeper whispers no secrets, whoever asks
    persuaded = rnd.persuaded_by.get(speaker, set())
    others = [h for h in hearers if h != speaker]
    return not all(h in persuaded or label(rnd.world, rnd.state, speaker, h) in allowed for h in others)


WITHHELD = "(starts to say something, then thinks better of it)"


def spoken_guarded(rnd: Round, speaker: str, words: str) -> list[str]:
    """Guarded facts the speaker holds whose leak words appear in what it says."""
    world = rnd.world
    return [f for f in world.characters[speaker].guarded
            if world.facts[f].leak_words and believes(rnd.state, speaker, f) and mentions(world, f, words)]


def may_tell(rnd: Round, speaker: str, fact: str, present: list[str]) -> list[str]:
    """The people present the speaker would tell a guarded fact to, one at a time."""
    return [p for p in present if not guarded(rnd, speaker, fact, [p])]


def speak(ctx: "Ctx") -> None:
    rnd, world, state = ctx.rnd, ctx.rnd.world, ctx.rnd.state
    actor = ctx.actor
    here = area_of(world, state, actor) or ""
    to = ctx.params.get("to")
    everyone = is_everyone(to)
    asked = [] if everyone else [t for t in (to if isinstance(to, list) else [to]) if t and t != actor]
    volume = volume_of(ctx.params.get("volume"), to)
    heard = rnd.chronicle.policy.speech(rnd, actor, volume, asked, everyone)
    hearers = [h for h in heard.hearers if h != actor]
    told = heard.addressed
    if heard.unheard:
        rnd.log("addressed_unheard", speaker=actor, to=heard.unheard, volume=str(volume))
    words = ctx.params.get("words") or ""
    listed = list(ctx.facts)  # already checked against the words where model replies enter (D23)
    # Words that state a guarded fact count as saying it, listed or not (review T2).
    said = list(dict.fromkeys([*listed, *spoken_guarded(rnd, actor, words)]))
    facts = [f for f in said if shareable(rnd, actor, f) and not guarded(rnd, actor, f, hearers)]
    dropped = [f for f in said if f not in facts]
    if dropped:
        rnd.log("facts_dropped", speaker=actor, facts=dropped, reason="not held, or guarded")
    withheld = [f for f in dropped if f in world.characters[actor].guarded and shareable(rnd, actor, f)]
    if withheld:
        # The engine cannot unsay part of a sentence, so a line that would give away a guarded fact is not
        # heard at all: the facts list alone would not stop the words from reaching the player.
        rnd.log("words_withheld", speaker=actor, facts=withheld, words=words)
        words, facts = WITHHELD, []
    manner = ctx.out.get("manner", "calm")
    shout = volume == "shout"
    rnd.lines.append({"speaker": actor, "to": asked, "listeners": hearers, "words": words, "facts": facts,
                      "manner": str(manner), "everyone": everyone, "volume": str(volume), "unheard": heard.unheard})
    ctx.out.update(listeners=hearers, facts=facts, shout=shout, volume=str(volume))
    names = ", ".join(rnd.name(n) for n in asked)
    how = {"whisper": "whispered", "talk": "said", "shout": "shouted"}[str(volume)]
    spoken = f'{rnd.name(actor)} {how}{" to everyone" if everyone else f" to {names}" if asked else ""}: "{words}"'
    rnd.chronicle.record(
        "said", spoken, partial=partial_text(world, state, volume, rnd.name(actor),
                                             [rnd.name(n) for n in (told or asked)], here),
        witnesses=heard.witnesses, actor=actor, targets=asked, area=here, importance="normal", words=words,
        to=asked, told=told, unheard=heard.unheard, everyone=everyone, facts=facts, shout=shout,
        volume=str(volume), manner=str(manner), line=len(rnd.lines) - 1,
        after_ending=bool(ctx.out.get("last_words")))
    for person in heard.unheard:
        # She is told plainly that her words did not carry (fail visibly, D45); an NPC learns it from its view.
        rnd.chronicle.record("notice", f"{rnd.name(person)} is too far away to hear {rnd.name(actor)}.",
                             witnesses=rnd.chronicle.policy.only(actor), actor=actor, targets=[person], area=here,
                             importance="low", unheard=person)
    if ctx.persuade and not withheld:
        # D22: persuasion is aimed at whom the speaker addresses; the rest overhear.
        for listener in told:
            if listener != world.player_id:
                landed = persuasion_roll(rnd, actor, listener, asked=not everyone)
                if landed and str(manner) in ("calm", "friendly"):
                    calm(rnd, listener, actor)
    for listener in hearers:
        for fact in facts:
            add_claim(rnd, listener, fact, actor)
