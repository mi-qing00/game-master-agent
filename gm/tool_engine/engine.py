"""The rules engine: the only code that changes game state.

run_tool     one proposal -> validate, check, apply (on a copy)
observe      the world as the player's character perceives it: no coordinates, no unseen things
Game         one session: a player action and the monsters' turns, then knowledge, mode and notices
replay_step  re-run a logged step and report any difference
"""

from typing import Any

from pydantic import ValidationError

from gm.core.dice import Dice
from gm.core.grid import Grid, adjacent, compass
from gm.models import (
    DECLINE,
    PLAYER,
    DeclineArgs,
    GameState,
    GateState,
    Mode,
    MonsterDef,
    MonsterState,
    NpcDef,
    NpcState,
    Proposal,
    ReasonCode,
    Result,
    Step,
    ToolCall,
    World,
)
from gm.tool_engine.behaviors import BEHAVIORS
from gm.tool_engine.conditions import holds
from gm.tool_engine.modes import compute_mode
from gm.tool_engine.notices import step_notices
from gm.tool_engine.perception import monster_condition, refresh_knowledge, visible_entities
from gm.tool_engine.rules import hp_of, hp_tag, player_attack
from gm.tool_engine.tools import TOOLS
from gm.tool_engine.tools.interact import revealed_prices
from gm.tool_engine.witness import deliver, events_from_call, record_speech

DECLINE_TEXT = {
    "impossible": "you can't do that: {request}.",
    "not_in_world": "that doesn't exist here: {request}.",
    "unclear": "the game master didn't understand: {request}.",
}


def run_tool(
    world: World, state: GameState, actor: str, raw: dict[str, Any], dice: Dice, check_only: bool = False
) -> tuple[GameState, Result]:
    """Run one proposal. Returns (new_state, result).

    On any rejection the original state object is returned untouched.
    On success a modified deep copy is returned.
    With check_only, stop after the rules check: nothing is applied and no dice are rolled.
    """
    try:
        proposal = Proposal.model_validate(raw)
    except ValidationError as exc:
        problem = exc.errors()[0]["msg"]
        return state, Result.fail(ReasonCode.MALFORMED_PROPOSAL, f"Proposal must be {{action, argument}}: {problem}")

    hp = hp_of(world, state, actor)
    if hp is not None and hp[0] <= 0:
        return state, Result.fail(ReasonCode.ACTOR_DEFEATED, f"the {actor} has been defeated and cannot act.")
    if state.mode == Mode.ENDED:
        return state, Result.fail(ReasonCode.GAME_OVER, "the adventure is over.")

    tool_name = proposal.action
    if world.commands:
        # Commands come from the world file (D1); each names the v5 tool that carries it out.
        command = world.commands.get(proposal.action)
        tool_name = command.effects[0]["tool"] if command is not None else ""
    tool = TOOLS.get(tool_name)
    if tool is None:
        known = ", ".join(world.commands or TOOLS)
        return state, Result.fail(ReasonCode.UNKNOWN_ACTION, f"there is no action '{proposal.action}'. Known: {known}.")

    args, problem = tool.validate(proposal.argument)
    if args is None:
        return state, Result.fail(ReasonCode.MALFORMED_PROPOSAL, f"Bad argument for {tool.name}: {problem}")

    verdict = tool.check(world, state, actor, args)
    if not verdict.ok and verdict.reason == ReasonCode.TARGET_NOT_ADJACENT and actor == PLAYER:
        # The one refusal with a mechanical fix: walk up to the same target. Anything else ends the attempt.
        target = getattr(args, "target", None)
        if target:
            verdict.data["fix"] = {"action": "move", "argument": {"to": target}}
    if not verdict.ok or check_only:
        return state, verdict

    work = state.model_copy(deep=True)
    return work, tool.apply(world, work, actor, args, dice)


def status(world: World, state: GameState) -> str:
    if state.player.hp <= 0:
        return "lost"
    monsters = [e for e in state.entities.values() if isinstance(e, MonsterState)]
    if monsters and all(m.hp <= 0 for m in monsters):
        return "won"
    return "playing"


def observe(world: World, state: GameState) -> dict[str, Any]:
    """What the model is shown: the character's perception, never the whole world.

    No coordinates (the engine does all spatial reasoning), nothing the player
    has not seen, and no monster HP numbers.
    """
    grid = Grid(world)
    me = state.player.pos
    visible = visible_entities(world, state)
    nearby = []
    for name in state.player.known:
        entity = state.entities[name]
        definition = world.entities[name]
        item: dict[str, Any] = {"name": name, "kind": definition.kind.value, "visible": name in visible}
        if not item["visible"]:
            item["note"] = "out of sight; you saw it earlier"
            nearby.append(item)
            continue
        item["zone"] = grid.zone_of(entity.pos) or "doorway"
        item["direction"] = compass(me, entity.pos)
        item["adjacent"] = adjacent(me, entity.pos)
        if item["adjacent"]:
            item["distance"] = 0
        else:
            goals = grid.approach_tiles(state, PLAYER, entity.pos)
            path = grid.shortest_path(state, PLAYER, goals)
            item["distance"] = len(path) if path is not None else None
        if isinstance(entity, GateState):
            item["open"] = entity.open
        elif isinstance(entity, MonsterState):
            assert isinstance(definition, MonsterDef)
            item["condition"] = monster_condition(entity.hp, definition.max_hp).value
        elif isinstance(entity, NpcState):
            assert isinstance(definition, NpcDef)
            # What anyone can see on the stall, and only the prices the player has been told.
            item["on_display"] = sorted(entity.stock)
            known = revealed_prices(world, state, name)
            item["prices"] = {i: p for i, p in definition.sells.items() if i in entity.stock and i in known}
            item["met"] = any(m.kind == "said" for m in entity.memory)
            if item["met"]:
                item["called"] = definition.display_name
        nearby.append(item)

    zone = grid.zone_of(me)
    hints = [h.text for h in world.hints if (h.zone is None or h.zone == zone) and holds(state, h.when)]
    return {
        "turn": state.turn,
        "mode": state.mode.value,
        "status": status(world, state),
        "zone": zone or "doorway",
        "hp": state.player.hp,
        "max_hp": state.player.max_hp,
        "hp_tag": hp_tag(state.player.hp, state.player.max_hp).value,
        "attack": player_attack(world, state),
        "wielding": state.player.equipped or "bare hands",
        "talking_to": state.talking_to,
        "inventory": list(state.player.inventory),
        "equipped": state.player.equipped,
        "zones": list(world.zones),
        "nearby": nearby,
        "heard_of": dict(state.player.heard_of),
        "atmosphere": hints,
    }


class Game:
    """One play session. Pure: no files, no model. Storage and the agent wrap it."""

    def __init__(self, world: World, state: GameState, dice: Dice | None = None) -> None:
        self.world = world
        self.state = state
        self.dice = dice or Dice()
        # Keep derived bookkeeping consistent with the map (matters for hand-edited states).
        refresh_knowledge(world, self.state)
        self.state.mode = compute_mode(world, self.state)

    def act(self, proposal: dict[str, Any]) -> Step:
        """One player tool call and the time it takes.

        Exploration: the player acts, then each monster takes its turn (a chase moves it closer).
        The moment the player and a monster become adjacent, combat starts: whoever is left
        does not act, and initiative is rolled (1d20 each, ties go to the player).

        Combat: one round per player action, each side acting once in initiative order:
        monsters ahead of the player act first, then the player, then the rest. A refused
        action passes no time, so nobody acts. Questions and "done" never reach the engine.
        """
        before = self.state.model_copy(deep=True)
        dice: list[int] = []

        def rolls() -> list[int]:
            taken = self.dice.take_rolls()
            dice.extend(taken)
            return taken

        monsters: list[ToolCall] = []
        monsters_first = 0
        initiative: dict[str, int] = {}
        state = self.state
        if isinstance(proposal, dict) and proposal.get("action") == DECLINE:
            result = self._decline(proposal)
            player_call = ToolCall(actor=PLAYER, proposal=proposal, result=result, rolls=rolls())
            time_passed = False
        elif state.mode == Mode.COMBAT:
            _, verdict = run_tool(self.world, state, PLAYER, proposal, self.dice, check_only=True)
            if not verdict.ok:
                result, time_passed = verdict, False
                player_call = ToolCall(actor=PLAYER, proposal=proposal, result=result, rolls=rolls())
            else:
                time_passed = True
                ahead, behind = self._turn_order(state)
                state = state.model_copy(deep=True)
                state, monsters = self._monster_turns(state, ahead, rolls)
                monsters_first = len(monsters)
                after_player, result = run_tool(self.world, state, PLAYER, proposal, self.dice)
                if result.ok:
                    state = after_player
                player_call = ToolCall(actor=PLAYER, proposal=proposal, result=result, rolls=rolls())
                state, later = self._monster_turns(state, behind, rolls)
                monsters += later
                state.round += 1
        else:
            state, result = run_tool(self.world, state, PLAYER, proposal, self.dice)
            player_call = ToolCall(actor=PLAYER, proposal=proposal, result=result, rolls=rolls())
            time_passed = result.ok
            if result.ok:
                refresh_knowledge(self.world, state)
                if compute_mode(self.world, state) == Mode.COMBAT:
                    initiative = self._start_combat(state, rolls)
                else:
                    for name in self._monsters():
                        state, taken = self._monster_turns(state, [name], rolls)
                        monsters += taken
                        refresh_knowledge(self.world, state)
                        if compute_mode(self.world, state) == Mode.COMBAT:
                            initiative = self._start_combat(state, rolls)
                            break

        if time_passed:
            refresh_knowledge(self.world, state)
            state.mode = compute_mode(self.world, state)
            if state.mode != Mode.COMBAT:
                state.initiative, state.round = [], 0
            self._update_focus(state, player_call)

        notices = step_notices(self.world, before, state, player_call, monsters, monsters_first, initiative)
        ordered = [*monsters[:monsters_first], player_call, *monsters[monsters_first:]]
        events = [e for call in ordered for e in events_from_call(self.world, state, call)]
        if time_passed:
            deliver(self.world, state, events, notices)

        self.state = state
        return Step(
            player=player_call,
            monsters=monsters,
            monsters_first=monsters_first,
            initiative=initiative,
            dice=dice,
            notices=notices,
            events=events,
            state_before=before,
            state_after=state.model_copy(deep=True),
        )

    def _monsters(self) -> list[str]:
        return [n for n, d in self.world.entities.items() if isinstance(d, MonsterDef)]

    def _monster_turns(self, state: GameState, names: list[str], rolls: Any) -> tuple[GameState, list[ToolCall]]:
        """Each named monster takes one turn, chosen by its behavior. Defeated monsters and
        monsters with nothing to do are skipped; nothing acts once the adventure is over."""
        calls = []
        for name in names:
            if compute_mode(self.world, state) == Mode.ENDED:
                break
            definition = self.world.entities[name]
            assert isinstance(definition, MonsterDef)
            monster_proposal = BEHAVIORS[definition.behavior](self.world, state, name)
            if monster_proposal is None:
                continue
            state, monster_result = run_tool(self.world, state, name, monster_proposal, self.dice)
            calls.append(ToolCall(actor=name, proposal=monster_proposal, result=monster_result, rolls=rolls()))
        return state, calls

    def _start_combat(self, state: GameState, rolls: Any) -> dict[str, int]:
        """Roll initiative for the player and every living monster, and set the turn order."""
        fighters = [PLAYER] + [n for n in self._monsters() if (hp_of(self.world, state, n) or (0, 0))[0] > 0]
        initiative = {}
        for name in fighters:
            initiative[name] = self.dice.roll(self.world.rules.hit_die)
        rolls()
        state.initiative = sorted(fighters, key=lambda n: (-initiative[n], n != PLAYER, n))
        state.round = 1
        state.mode = Mode.COMBAT
        return initiative

    def _turn_order(self, state: GameState) -> tuple[list[str], list[str]]:
        """Who acts before and after the player this round. A state that is already in combat
        without an order (written by hand, or saved before initiative existed) lets the player go first."""
        order = state.initiative or [PLAYER, *self._monsters()]
        index = order.index(PLAYER) if PLAYER in order else 0
        return order[:index], order[index + 1:]

    def _update_focus(self, state: GameState, call: ToolCall) -> None:
        """Talking to an NPC starts a conversation; walking away or fighting ends it."""
        if call.proposal.get("action") == "interact" and "briefing" in call.result.data:
            state.talking_to = call.result.data["target"]
        elif state.talking_to is not None:
            partner = state.entities[state.talking_to]
            if state.mode != Mode.EXPLORATION or not adjacent(state.player.pos, partner.pos):
                state.talking_to = None

    def record_speech(self, npc: str, line: str, fact_ids: list[str]) -> None:
        """Store an NPC's spoken line in its memory and the journal; mark shared facts as told."""
        record_speech(self.world, self.state, npc, line, fact_ids)

    @staticmethod
    def _decline(proposal: dict[str, Any]) -> Result:
        """The model refuses a request no tool covers. Logged like any refusal; changes nothing."""
        try:
            args = DeclineArgs.model_validate(proposal.get("argument", {}))
        except ValidationError as exc:
            return Result.fail(ReasonCode.MALFORMED_PROPOSAL, f"Bad argument for decline: {exc.errors()[0]['msg']}")
        text = DECLINE_TEXT[args.reason.value].format(request=args.request or "that request").replace(
            ": that request.", ".")
        return Result.fail(ReasonCode.DECLINED, text, decline_reason=args.reason.value, request=args.request)

    def observe(self) -> dict[str, Any]:
        return observe(self.world, self.state)


def replay_step(world: World, step: Step) -> list[str]:
    """Re-run a logged step from its state_before with its recorded dice.

    Returns a list of differences; an empty list means the log is faithful.
    """
    rolls = step.dice or list(step.player.rolls) + [r for call in step.monsters for r in call.rolls]
    game = Game(world, step.state_before.model_copy(deep=True), Dice(scripted=rolls))
    try:
        again = game.act(step.player.proposal)
    except Exception as exc:  # a replay must report, not crash
        return [f"replay raised {type(exc).__name__}: {exc}"]

    problems = []
    if again.player.result != step.player.result:
        problems.append("player result differs")
    if [c.proposal for c in again.monsters] != [c.proposal for c in step.monsters]:
        problems.append("monster proposals differ")
    if [c.result for c in again.monsters] != [c.result for c in step.monsters]:
        problems.append("monster results differ")
    if again.monsters_first != step.monsters_first or again.initiative != step.initiative:
        problems.append("turn order differs")
    if again.notices != step.notices:
        problems.append("notices differ")
    if again.state_after != step.state_after:
        problems.append("state_after differs")
    return problems
