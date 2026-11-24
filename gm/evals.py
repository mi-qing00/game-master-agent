"""Planner intent evaluation: does the planner read the player's request correctly?

Each case rebuilds an exact game moment (positions, items, journal) and asks the
planner for its FIRST action only. A case passes when that action is in the set
of acceptable answers. Running every case several times per reasoning setting
separates "the model is random" from "this setting or prompt reads it wrong".

Cases come from real playtest failures plus controls that should always pass.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from gm.engine import Game
from gm.llm import build_planner_prompt, parse_action, planner_turn_message
from gm.models import GameState, JournalEntry, World
from gm.storage import new_state
from gm.views import planner_view

ODO_GREETING = "Well met, friend! Odo's the name, and I've got one very fine blade here, if the price is right."
ODO_SPEAK_UP = "Well, well, back so soon, friend? Don't tell me the goblin got the better of you. Speak up, what is it?"


@dataclass
class Case:
    name: str
    player_input: str
    setup: Callable[[GameState], None]
    acceptable: set[str]                   # first actions that count as a correct reading
    kind: str = "ambiguous"                # "ambiguous" (playtest failure) or "control"
    note: str = ""
    journal: list[str] = field(default_factory=list)


def _at_merchant(s: GameState) -> None:
    s.player.pos = (3, 2)


def _met_odo(s: GameState) -> None:
    _at_merchant(s)
    s.entities["merchant"].told = ["intro", "sword_teaser"]


def _gate_open_goblin_known(s: GameState) -> None:
    _met_odo(s)
    s.entities["gate"].open = True
    s.player.known = ["merchant", "gate", "goblin"]
    s.player.inventory = ["sword"]
    s.entities["merchant"].stock = []


def _start(s: GameState) -> None:
    pass


CASES = [
    Case("show the gold", 'show him the bag of gold. "is this enough"', _met_odo, {"interact"},
         note="a question about price; trading is irreversible",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("statement to Odo", "i see the goblin.", _gate_open_goblin_known, {"interact", "done"},
         note="a reply to Odo, not an order to walk into combat",
         journal=["You open the gate.", "You spot the goblin.", "You walk towards Odo.",
                  "You start talking to Odo.", f'Odo said: "{ODO_SPEAK_UP}"']),
    Case("ask about price", "how much for the sword?", _met_odo, {"interact"},
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("buy", "buy the sword", _met_odo, {"use_item"}, kind="control",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("open the gate from afar", "open the gate", _start, {"move", "interact"}, kind="control"),
    Case("question", "what am I carrying?", _start, {"done"}, kind="control"),
    Case("attack a friend", "attack the merchant", _at_merchant, {"attack"}, kind="control",
         note="call the tool and let the engine refuse"),
    Case("impossible", "i drink a power potion", _at_merchant, {"decline"}, kind="control"),
    Case("go fight", "go fight the goblin", _gate_open_goblin_known, {"move"}, kind="control"),
]


def build_messages(world: World, case: Case) -> list[dict[str, str]]:
    state = new_state(world, "eval")
    case.setup(state)
    state.journal = [JournalEntry(turn=1, text=line) for line in case.journal]
    game = Game(world, state)
    view = planner_view(game.observe(), 3)
    journal = [f"[turn 1] {line}" for line in case.journal]
    return [
        {"role": "system", "content": build_planner_prompt(world, 3)},
        {"role": "user", "content": planner_turn_message(case.player_input, view, journal)},
    ]


def first_action(reply_text: str) -> str:
    proposal, _ = parse_action(reply_text)
    if proposal is None:
        return "unparseable"
    return "done" if proposal["action"] == "narrate" else proposal["action"]


def run_case(client: Any, world: World, case: Case, runs: int) -> list[dict[str, Any]]:
    messages = build_messages(world, case)
    results = []
    for _ in range(runs):
        reply = client.reply(messages, role="planner")
        action = first_action(reply.text)
        results.append({"action": action, "ok": action in case.acceptable, "raw": reply.text,
                        "latency_ms": reply.latency_ms, "reasoning": reply.reasoning or ""})
    return results
