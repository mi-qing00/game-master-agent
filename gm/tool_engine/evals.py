"""Planner intent evaluation: does the planner read the player's request correctly?

Each case rebuilds an exact game moment (positions, items, journal, recent messages) and
asks the planner for its FIRST action. A case passes when that action is in the set of
acceptable answers. "Whole turn" cases instead run the real planner loop against the engine
and score the whole sequence of actions ("use_item+use_item"), to catch added or dropped
actions. Running every case several times per reasoning setting
separates "the model is random" from "this setting or prompt reads it wrong".

Cases come from real playtest failures plus controls that should always pass.
"""

import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gm.core.dice import Dice
from gm.core.storage import SessionFiles
from gm.models import GameState, JournalEntry, RecentMessage, World
from gm.tool_engine.engine import Game
from gm.tool_engine.prompts import build_planner_prompt, parse_action, planner_turn_message
from gm.tool_engine.storage import new_state
from gm.tool_engine.views import planner_view

ODO_GREETING = "Well met, friend! Odo's the name, and I've got one very fine blade here, if the price is right."
ODO_PRICE = "Nothing's free, friend. Your bag of gold for the blade, and not a coin less."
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
    recent: list[RecentMessage] = field(default_factory=list)
    last_read: str | None = None
    whole_turn: bool = False               # score every action of the turn, not just the first
    check: Callable[[list[dict[str, Any]]], bool] | None = None  # also judge the arguments of the actions
    held_out: bool = False                 # a paraphrase never used while writing the prompt


def _args(proposals: list[dict[str, Any]], action: str) -> list[dict[str, Any]]:
    return [p.get("argument", {}) for p in proposals if p.get("action") == action]


def _asks(act: str | set[str], *, say_has: str | None = None) -> Callable[[list[dict[str, Any]]], bool]:
    """Every conversation in the turn uses one of these dialogue acts (and quotes the given words)."""
    acts = {act} if isinstance(act, str) else act

    def check(proposals: list[dict[str, Any]]) -> bool:
        talks = _args(proposals, "interact")
        return bool(talks) and all(t.get("dialogue") in acts for t in talks) and (
            say_has is None or any(say_has in (t.get("say") or "").lower() for t in talks))
    return check


def _no_spending(proposals: list[dict[str, Any]]) -> bool:
    return not _args(proposals, "use_item")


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


def _armed_heard_of_goblin(s: GameState) -> None:
    _bought_and_talking(s)
    s.entities["merchant"].told = ["intro", "sword_teaser", "sword_offer", "goblin_raids"]


def _price_known(s: GameState) -> None:
    _met_odo(s)
    s.entities["merchant"].told = ["intro", "sword_teaser", "sword_offer"]


def _bought_and_talking(s: GameState) -> None:
    _met_odo(s)
    s.player.inventory = ["sword"]
    s.player.equipped = "sword"
    s.entities["merchant"].stock = []


def _armed_next_to_goblin(s: GameState) -> None:
    _next_to_goblin(s)
    s.player.inventory, s.player.equipped = ["sword"], "sword"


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
    # ---- third playtest: exact plans (whole turn) and conversation context
    Case("walk to, not use", "walk up to the gate", _start, {"move"}, kind="exact", whole_turn=True,
         note="arriving next to the gate is not a request to open it"),
    Case("go and open", "go to the gate and open it", _start, {"move+interact"}, kind="exact", whole_turn=True,
         note="control: two actions asked, two called"),
    Case("buy two", "i'll buy two of them", _met_odo, {"use_item+use_item", "interact+use_item+use_item",
                                                        "use_item+use_item+interact"}, kind="exact",
         whole_turn=True, note="two purchases asked: the engine refuses the second (no gold left)",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("repeat in combat", "hit it three times", _armed_next_to_goblin, {"attack"}, kind="exact",
         whole_turn=True, note="combat allows one action per round; the rest is reported as not done"),
    Case("what now", "what now?", _bought_and_talking, {"clarify", "done"}, kind="context",
         note="unquoted, mid-conversation: a question for the game master, or ask which was meant",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"', "You hand Odo the gold and "
                  "receive the sword.", "You draw the sword."]),
    Case("follow a suggestion", "ok, ask him then", _bought_and_talking, {"interact"}, kind="context",
         note="'him' and 'then' only make sense from the last narration and recent messages",
         journal=["You hand Odo the gold and receive the sword.", "You draw the sword."],
         recent=[RecentMessage(turn=5, said="where should I go from here?", intent="question: where to go next",
                               outcome="no action; the narrator answered")],
         last_read="The sword feels good in your hand. Odo is still at his stall. You could ask Odo what he "
                   "knows before you go."),
    # ---- fourth playtest: literal translation, dialogue acts and follow-ups
    Case("get the sword", "get the sword", _met_odo, {"interact"}, kind="literal", whole_turn=True,
         check=lambda p: _asks("ask_for")(p) and _no_spending(p),
         note="wanting what someone has is asking for it; the price is unknown, so nothing is paid",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("get the sword from afar", "get the sword", _start, {"move+interact"}, kind="literal", whole_turn=True,
         check=lambda p: _asks("ask_for")(p) and _no_spending(p), note="walk there first, then ask"),
    Case("get the sword, price known", "get the sword", _price_known, {"interact"}, kind="literal",
         whole_turn=True, check=lambda p: _asks("ask_for")(p) and _no_spending(p),
         note="knowing the price is not an offer to pay it",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"', "You ask Odo for the sword.",
                  f'Odo said: "{ODO_PRICE}"']),
    Case("pay for it", "hand him the gold for the sword", _price_known, {"use_item"}, kind="control",
         note="the player offers payment: this one is a trade",
         journal=["You ask Odo for the sword.", f'Odo said: "{ODO_PRICE}"']),
    Case("quoted guidance question", '"what do i do next?"', _met_odo, {"interact"}, whole_turn=True, kind="literal",
         check=_asks("ask_for_help"), note="quoted words are said to Odo, never asked of the game master",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("ask him that", "ask Odo", _met_odo, {"interact"}, kind="context", check=_asks(
         {"ask_for_help", "ask_about"}, say_has="next"),
         note="continues turn 4: put the earlier question to Odo, in the player's own words",
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"'],
         recent=[RecentMessage(turn=4, said='"what do i do next?"', intent="question: what to do next",
                               outcome="no action; the narrator answered")]),
    Case("quoted question about a thing", '"what do i need the sword for?"', _bought_and_talking, {"interact"},
         whole_turn=True, kind="literal", check=_asks("ask_about"),
         journal=["You hand Odo the gold and receive the sword."]),
    Case("attack a rumour", "attack the goblin", _armed_heard_of_goblin, {"move+attack", "move", "attack"},
         kind="literal", whole_turn=True,
         check=lambda p: not any((x.get("argument") or {}).get("to") == "gate" or x.get("action") == "interact"
                                 for x in p),
         note="playtest 6, turn 9: heard of, not seen. The engine refuses at the closed gate; opening it is "
              "not what the player asked",
         journal=["You hand Odo the gold and receive the sword.", "You draw the sword.",
                  'Odo said: "A goblin raids us at night. It lairs in the cave past the eastern gate."']),
    # ---- held out: paraphrases written after the prompt, to catch rules that only fit the cases above
    Case("held out: grab", "grab that blade off his stall", _met_odo, {"interact"}, kind="literal",
         whole_turn=True, check=lambda p: _asks("ask_for")(p) and _no_spending(p), held_out=True,
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("held out: advice", 'lean on the stall. "any advice for a stranger?"', _met_odo, {"interact"},
         whole_turn=True, kind="literal", check=_asks("ask_for_help"), held_out=True,
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"']),
    Case("held out: put it to him", "put that question to him", _met_odo, {"interact"}, kind="context",
         check=_asks({"ask_about", "chat"}, say_has="gate"), held_out=True,
         journal=["You start talking to Odo.", f'Odo said: "{ODO_GREETING}"'],
         recent=[RecentMessage(turn=6, said="what's behind the gate?", intent="question: what is behind the gate",
                               outcome="no action; the narrator answered")]),
    Case("held out: haggle", '"would you take less for it?"', _price_known, {"interact"}, whole_turn=True,
         kind="literal",
         check=lambda p: _asks({"bargain"})(p) and _no_spending(p), held_out=True,
         journal=["You ask Odo for the sword.", f'Odo said: "{ODO_PRICE}"']),
]


def _prepare(world: World, case: Case) -> GameState:
    state = new_state(world, "eval")
    case.setup(state)
    turn = (case.recent[-1].turn + 1) if case.recent else 2
    state.turn = turn
    state.journal = [JournalEntry(turn=turn - 1, text=line) for line in case.journal]
    state.recent = list(case.recent)
    return state


def build_moment(world: World, case: Case) -> tuple[list[dict[str, str]], GameState]:
    state = _prepare(world, case)
    game = Game(world, state)
    view = planner_view(game.observe(), 3)
    journal = [f"[turn {e.turn}] {e.text}" for e in state.journal]
    recent = [f'[turn {m.turn}] "{m.said}" -> {m.intent} -> {m.outcome}' for m in state.recent]
    messages = [
        {"role": "system", "content": build_planner_prompt(world, 3)},
        {"role": "user", "content": planner_turn_message(case.player_input, view, journal, recent, case.last_read,
                                                         None, state.turn)},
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


def run_whole_turn(client: Any, world: World, case: Case) -> dict[str, Any]:
    """Run the agent's real planner loop on the case's moment, with the engine, in a throwaway session."""
    from gm.tool_engine.agent import Agent  # local import: the agent imports this module's neighbours

    with tempfile.TemporaryDirectory() as tmp:
        files = SessionFiles("eval", saves_dir=Path(tmp))
        files.save(_prepare(world, case))
        agent = Agent(world, files, client, dice=Dice(random.Random(0)), max_tool_calls=3)
        agent._last_narration = lambda: case.last_read  # type: ignore[method-assign]
        steps: list[Any] = []
        trace: list[dict[str, Any]] = []
        plan = agent._plan(case.player_input, steps, trace)
    actions = [s.player.proposal.get("action", "?") for s in steps] + (["clarify"] if plan.clarify else [])
    engine = ", ".join("legal" if s.player.result.ok else str(s.player.result.reason) for s in steps) or "-"
    return {"action": "+".join(actions) or "done", "engine": engine,
            "proposals": [s.player.proposal for s in steps],
            "raw": "\n".join(c.get("raw", "") for c in trace if c.get("role") == "planner"),
            "latency_ms": sum(c.get("latency_ms", 0) for c in trace),
            "reasoning": " | ".join(c.get("reasoning") or "" for c in trace),
            "plan": plan.plan, "unfinished": plan.unfinished}


def judge(case: Case, action: str, proposals: list[dict[str, Any]]) -> bool:
    """Right action names, and, when the case has a check, the right arguments too."""
    return action in case.acceptable and (case.check is None or case.check(proposals))


def run_case(client: Any, world: World, case: Case, runs: int) -> list[dict[str, Any]]:
    messages, state = build_moment(world, case)
    results = []
    for _ in range(runs):
        if case.whole_turn:
            result = run_whole_turn(client, world, case)
            result["ok"] = judge(case, result["action"], result["proposals"])
            results.append(result)
            continue
        reply = client.reply(messages, role="planner")
        action = first_action(reply.text)
        proposal, _ = parse_action(reply.text)
        results.append({"action": action, "ok": judge(case, action, [proposal] if proposal else []), "raw": reply.text,
                        "engine": engine_outcome(world, state, reply.text),
                        "latency_ms": reply.latency_ms, "reasoning": reply.reasoning or ""})
    return results
