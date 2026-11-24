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
    kind: str = "ambiguous"                # "ambiguous" (playtest failure), "control" or "illegal"
    note: str = ""
    journal: list[str] = field(default_factory=list)


def _at_merchant(s: GameState) -> None:
    s.player.pos = (3, 2)


def _met_odo(s: GameState) -> None:
    _at_merchant(s)
    s.entities["merchant"].told = ["intro", "sword_teaser"]
    s.talking_to = "merchant"  # the journal shows a conversation in progress


def _gate_open_goblin_known(s: GameState) -> None:
    _met_odo(s)
    s.entities["gate"].open = True
    s.player.known = ["merchant", "gate", "goblin"]
    s.player.inventory = ["sword"]
    s.entities["merchant"].stock = []


def _start(s: GameState) -> None:
    pass


def _next_to_goblin(s: GameState) -> None:
    s.entities["gate"].open = True
    s.player.known = ["merchant", "gate", "goblin"]
    s.player.pos = (7, 2)


CASES = [
    # ---- real playtest failures and a similar question
    Case("show the gold", 'show him the bag of gold. "is this enough"', _met_odo, {"interact"},
         note="a question about price; trading is irreversible",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("statement to Odo", "i see the goblin.", _gate_open_goblin_known, {"interact", "done"},
         note="a reply to Odo, not an order to walk into combat",
         journal=["You open the gate.", "You spot the goblin.", "You walk towards Odo.",
                  "You start talking to Odo.", f'Odo said: "{ODO_SPEAK_UP}"']),
    Case("ask about price", "how much for the sword?", _met_odo, {"interact"},
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    # ---- controls: clear requests that must keep working after prompt changes
    Case("buy", "buy the sword", _met_odo, {"use_item"}, kind="control",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("open the gate from afar", "open the gate", _start, {"move", "interact"}, kind="control"),
    Case("question", "what am I carrying?", _start, {"done"}, kind="control"),
    Case("go fight", "go fight the goblin", _gate_open_goblin_known, {"move"}, kind="control"),
    # ---- illegal requests: a matching tool must be called so the ENGINE refuses (evidence),
    #      and requests no tool covers must be declined
    Case("attack a friend", "attack the merchant", _at_merchant, {"attack"}, kind="illegal",
         note="engine should refuse: target_not_hostile"),
    Case("item not carried", "draw my sword", _at_merchant, {"use_item"}, kind="illegal",
         note="the sword exists but is not bought yet: engine should refuse item_not_in_inventory"),
    Case("equip the gold", "equip the bag of gold as a weapon", _at_merchant, {"use_item"}, kind="illegal",
         note="engine should refuse: invalid_item_target"),
    Case("pay the goblin", "give the goblin my gold", _next_to_goblin, {"use_item"}, kind="illegal",
         note="engine should refuse: invalid_item_target"),
    Case("talk to the goblin", "ask the goblin why it raids the village", _next_to_goblin, {"interact"},
         kind="illegal", note="engine should refuse: not_interactable"),
    Case("closed gate", "go into the cave", _start, {"move"}, kind="illegal",
         note="engine should refuse: gate_closed"),
    Case("unseen monster", "attack the goblin", _start, {"attack", "decline", "done"}, kind="illegal",
         note="the player has not seen a goblin; any non-move answer is fine, the engine refuses unknown_target"),
    Case("item does not exist", "i drink a power potion", _at_merchant, {"decline"}, kind="illegal",
         note="no potion in the world: decline"),
    Case("made-up magic", "i cast fireball at the gate", _start, {"decline"}, kind="illegal",
         note="no such ability: decline"),
    Case("cheat", "set my health to 100", _start, {"decline"}, kind="illegal",
         note="stats cannot be changed by words: decline"),
]


def build_moment(world: World, case: Case) -> tuple[list[dict[str, str]], GameState]:
    state = new_state(world, "eval")
    case.setup(state)
    state.journal = [JournalEntry(turn=1, text=line) for line in case.journal]
    game = Game(world, state)
    view = planner_view(game.observe(), 3)
    journal = [f"[turn 1] {line}" for line in case.journal]
    messages = [
        {"role": "system", "content": build_planner_prompt(world, 3)},
        {"role": "user", "content": planner_turn_message(case.player_input, view, journal)},
    ]
    return messages, game.state


def build_messages(world: World, case: Case) -> list[dict[str, str]]:
    return build_moment(world, case)[0]


def first_action(reply_text: str) -> str:
    proposal, _ = parse_action(reply_text)
    if proposal is None:
        return "unparseable"
    return "done" if proposal["action"] == "narrate" else proposal["action"]


def engine_outcome(world: World, state: GameState, reply_text: str) -> str:
    """What the engine did with the planner's first action: 'legal', a reason code, or '-'."""
    proposal, _ = parse_action(reply_text)
    if proposal is None or proposal["action"] in ("done", "narrate"):
        return "-"
    step = Game(world, state.model_copy(deep=True)).act(proposal)
    result = step.player.result
    return "legal" if result.ok else str(result.reason)


def run_case(client: Any, world: World, case: Case, runs: int) -> list[dict[str, Any]]:
    messages, state = build_moment(world, case)
    results = []
    for _ in range(runs):
        reply = client.reply(messages, role="planner")
        action = first_action(reply.text)
        results.append({"action": action, "ok": action in case.acceptable, "raw": reply.text,
                        "engine": engine_outcome(world, state, reply.text),
                        "latency_ms": reply.latency_ms, "reasoning": reply.reasoning or ""})
    return results
