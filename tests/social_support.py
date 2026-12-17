"""Helpers for social-world tests: the shipped inn, fresh rounds, and a scripted model client."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from gm.core.dice import Dice
from gm.core.llm import ModelReply
from gm.core.storage import WORLDS
from gm.models.social import SocialState, SocialWorld
from gm.social.chronicle import perceived
from gm.social.engine import new_social_state
from gm.social.loop import SocialLoop
from gm.social.round import Round
from gm.social.storage import load_social_world

INN_PATH: Path = WORLDS["blood_moon"]


def inn() -> SocialWorld:
    return load_social_world(INN_PATH)


def inn_data() -> dict:
    return json.loads(INN_PATH.read_text())


def fresh(world: SocialWorld | None = None) -> tuple[SocialWorld, SocialState]:
    world = world or inn()
    return world, new_social_state(world, "test")


def make_round(world: SocialWorld, state: SocialState, number: int = 1, rolls: list[int] | None = None) -> Round:
    state.round = number
    return Round(world=world, state=state, dice=Dice(scripted=rolls or []), number=number)


def seen(rnd: Round, who: str) -> list[str]:
    """Everything `who` perceived so far, kept rounds and this one (their view of the chronicle, D44)."""
    return perceived(rnd.chronicle.events(), who)


def place(state: SocialState, who: str, pos: tuple[int, int]) -> None:
    state.characters[who].pos = pos


def pending_ids(messages: list[dict[str, str]]) -> list[str]:
    """Claim ids an NPC is asked to judge, read from its briefing."""
    text = messages[-1]["content"]
    match = re.search(r"CLAIMS TO JUDGE[^:]*: (\[.*\])", text)
    return [c["id"] for c in json.loads(match.group(1))] if match else []


Reply = dict[str, Any] | str | Callable[[list[dict[str, str]]], dict[str, Any] | str]


class Script:
    """A model client driven by a script. Interpreter replies are a list (one per player message);
    NPC replies are keyed (round, npc); anything unscripted is a no-op; the narrator writes a fixed line."""

    model = "scripted"

    def __init__(self, player: list[dict[str, Any]], npcs: dict[tuple[int, str], Reply] | None = None,
                 witness: Reply | None = None, choice: Reply | None = None) -> None:
        self.player = list(player)
        self.npcs = npcs or {}
        self.witness = witness
        self.choice = choice
        self.keys: list[str] = []
        self.narrated: list[str] = []  # what the narrator was given, round by round

    def reply_for(self, key: str, messages: list[dict[str, str]], role: str) -> ModelReply:
        self.keys.append(key)
        round_number = int(key.split(":")[0][1:])
        if ":interpreter:" in key:
            return self._text(self.player.pop(0), messages)
        if ":npc:" in key:
            npc = key.split(":")[2].split("#")[0]
            reply = self.npcs.get((round_number, npc), {})
            value = reply(messages) if callable(reply) else reply
            if isinstance(value, dict):
                # The harness demands a verdict per pending claim; unscripted ones are doubted (neutral).
                verdicts = {c: "doubt" for c in pending_ids(messages)}
                value = {**value, "beliefs": {**verdicts, **value.get("beliefs", {})}}
            return self._text(value, messages)
        if ":witness:" in key:
            return self._text(self.witness or {}, messages)
        if ":choice:" in key:
            return self._text(self.choice or {"believe": "none"}, messages)
        # The narrator keeps the slot contract (D44): a fixed line, then every line slot it was given, in order.
        self.narrated.append(messages[-1]["content"])
        slots = re.findall(r'"slot": "(\{L\d+\})"', messages[-1]["content"])
        return ModelReply(text="\n".join(["The fire crackles.", *slots]))

    @staticmethod
    def _text(reply: Reply, messages: list[dict[str, str]]) -> ModelReply:
        value = reply(messages) if callable(reply) else reply
        return ModelReply(text=value if isinstance(value, str) else json.dumps(value))


def believe_all(extra: dict[str, Any] | None = None) -> Callable[[list[dict[str, str]]], dict[str, Any]]:
    def reply(messages: list[dict[str, str]]) -> dict[str, Any]:
        return {"beliefs": {c: "believe" for c in pending_ids(messages)}, **(extra or {})}
    return reply


def act(command: str | None = None, move: str | None = None, **kw: Any) -> dict[str, Any]:
    params = kw.pop("params", {})
    return {"kind": "act", "move": move, "command": command, "params": params, **kw}


def play(script: Script, rolls: list[int] | None = None, world: SocialWorld | None = None,
         state: SocialState | None = None) -> SocialLoop:
    world = world or inn()
    loop = SocialLoop(world, state or new_social_state(world, "test"), script, dice=Dice(scripted=rolls or [10] * 50))
    while script.player and not loop.ended:
        outcome = loop.run_round("(scripted)")
        assert outcome.event.invariants == [], outcome.event.invariants
    return loop


def verdicts(rnd, actor="player"):
    return [r for r in rnd.records if r["kind"] == "verdict" and r["actor"] == actor]


def persuasion_rolls(rnd):
    return [r for r in rnd.records if r["kind"] == "persuasion" and not r.get("already_rolled")]
