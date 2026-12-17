"""Conversations: groups of people in one area who hear each other (brief C3).

What anyone says in a conversation reaches all its participants and nobody else. Talking to
someone already in a conversation joins it. `to: everyone` is a shout: everyone in the area joins.
Watchful characters outside see that it happens, never what is said.
"""

from typing import TYPE_CHECKING

from gm.models.social import Conversation, FactKind
from gm.social.grid import area_of, people_in
from gm.social.leaks import mentions
from gm.social.round import Round, add_claim, believes, calm, in_mood, label, persuasion_roll

if TYPE_CHECKING:
    from gm.social.primitives import Ctx

EVERYONE = "everyone"


def is_shout(to: object) -> bool:
    return to == EVERYONE or to == [EVERYONE]


def join(rnd: Round, area: str, speaker: str, named: list[str]) -> Conversation:
    """The conversation the speaker and the named listeners are now in: the union of any they were in."""
    state = rnd.state
    current = next((c for c in state.conversations if speaker in c.participants), None)
    if current is not None and named and not set(named) & set(current.participants):
        # D16: turning to talk to someone outside your conversation walks away from it.
        current.participants = [p for p in current.participants if p != speaker]
        rnd.log("conversation", id=current.id, left=[speaker])
        if len(current.participants) < 2:
            state.conversations.remove(current)
    people = {speaker, *named}
    joined = [c for c in state.conversations if c.area == area and people & set(c.participants)]
    for conversation in joined:
        people |= set(conversation.participants)
        state.conversations.remove(conversation)
    conversation = Conversation(id=joined[0].id if joined else f"t{state.next_id}", area=area,
                                participants=sorted(people), last_spoken=rnd.number)
    if not joined:
        state.next_id += 1
    state.conversations.append(conversation)
    before = set().union(*(set(c.participants) for c in joined)) if joined else set()
    rnd.log("conversation", id=conversation.id, participants=conversation.participants,
            joined=sorted(people - before) if joined else conversation.participants)
    return conversation


def shareable(rnd: Round, speaker: str, fact: str) -> bool:
    """A speaker can share what it believes; any accusation can be voiced, even as a guess (C3)."""
    if fact not in rnd.world.facts:
        return False
    return rnd.world.facts[fact].kind == FactKind.ACCUSATION or believes(rnd.state, speaker, fact)


def guarded(rnd: Round, speaker: str, fact: str, told: list[str]) -> bool:
    """A guarded fact stays unsaid unless the speaker feels right toward everyone it tells, or one of them
    persuaded it this round (brief: "only when cooperative toward the asker, or persuaded"; D19)."""
    allowed = rnd.world.characters[speaker].guarded.get(fact)
    if allowed is None:
        return False
    if in_mood(rnd, speaker, keeps_guarded=True):
        return True  # D40: a frightened innkeeper whispers no secrets, whoever asks
    if rnd.persuaded_by.get(speaker, set()) & set(told):
        return False
    return not all(label(rnd.world, rnd.state, speaker, other) in allowed for other in told)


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
    present = people_in(world, state, here, exclude=actor)
    to = ctx.params.get("to")
    shout = is_shout(to)
    asked = [t for t in (to if isinstance(to, list) else [to]) if t]
    named = present if shout else [t for t in asked if t in present]
    conversation = join(rnd, here, actor, named)
    listeners = [p for p in conversation.participants if p != actor and p in present]
    # Review T4: naming only oneself (or no one present) addresses nobody: the conversation still hears the
    # words, but no one is persuaded or asked to answer. An empty `to` never reaches here: the player's and
    # NPCs' empty audiences become their conversation first (engine.default_audience).
    if shout or not asked:
        told = listeners
    else:
        told = [n for n in named if n in listeners]
        if not named:
            rnd.log("addressed_absent", speaker=actor, to=asked)
    words = ctx.params.get("words") or ""
    listed = list(ctx.facts)  # already checked against the words where model replies enter (D23)
    # Words that state a guarded fact count as saying it, listed or not (review T2).
    said = list(dict.fromkeys([*listed, *spoken_guarded(rnd, actor, words)]))
    facts = [f for f in said if shareable(rnd, actor, f) and not guarded(rnd, actor, f, told)]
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
    rnd.lines.append({"speaker": actor, "to": named, "listeners": listeners, "words": words, "facts": facts,
                      "manner": str(manner), "shout": shout, "conversation": conversation.id})
    ctx.out.update(listeners=listeners, facts=facts, shout=shout, conversation=conversation.id)
    names = ", ".join(rnd.name(n) for n in named) or "nobody"
    rnd.remember(actor, "said", f'You said to {"everyone" if shout else names}: "{words}"')
    for listener in listeners:
        rnd.remember(listener, "heard", f'{rnd.name(actor)} said{" to everyone" if shout else ""}: "{words}"')
    for watcher, s in state.characters.items():
        if (watcher in listeners or watcher == actor or not s.alive or not world.characters[watcher].watchful
                or area_of(world, state, watcher) != here):
            continue
        rnd.remember(watcher, "saw", f"{rnd.name(actor)} speaks quietly with {names}.")
    if ctx.persuade and not withheld:
        # D22: persuasion is aimed at whom the speaker addresses; the rest of the conversation overhears.
        for listener in told:
            if listener != world.player_id:
                landed = persuasion_roll(rnd, actor, listener, asked=listener in named and not shout)
                if landed and str(manner) in ("calm", "friendly"):
                    calm(rnd, listener, actor)
    for listener in listeners:
        for fact in facts:
            add_claim(rnd, listener, fact, actor)
        # D22 (replaces D13): only the people addressed get a turn for it, the player's words included;
        # everyone in the conversation still hears and remembers the line, and judges its claims later.
        if listener in told and (actor == world.player_id or (listener in named and not shout)):
            rnd.request(listener, "addressed", f"{rnd.name(actor)} spoke to them")
    for fact in facts:
        accused = world.facts[fact].about
        if world.facts[fact].kind == FactKind.ACCUSATION and accused in listeners:
            rnd.request(accused, "reaction", f"accused by {rnd.name(actor)}")


def tidy(rnd: Round) -> None:
    """End of round: drop people who left or died; end conversations nobody spoke in."""
    world, state = rnd.world, rnd.state
    kept = []
    for conversation in state.conversations:
        people = [p for p in conversation.participants if state.characters[p].alive
                  and area_of(world, state, p) == conversation.area]
        idle = rnd.number - conversation.last_spoken >= world.rules.conversation_idle_rounds
        if len(people) < 2 or idle:
            rnd.log("conversation", id=conversation.id, ended=True, reason="idle" if idle else "people left")
            continue
        if people != conversation.participants:
            rnd.log("conversation", id=conversation.id, left=sorted(set(conversation.participants) - set(people)))
        conversation.participants = people
        kept.append(conversation)
    state.conversations = kept
