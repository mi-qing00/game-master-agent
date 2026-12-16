import re

from gm.core.dice import Dice
from gm.core.grid import adjacent
from gm.models import (
    PLAYER,
    DialogueAct,
    GameState,
    GateState,
    InteractArgs,
    MonsterDef,
    NpcDef,
    NpcFact,
    NpcState,
    ReasonCode,
    Result,
    World,
)
from gm.tool_engine.conditions import holds
from gm.tool_engine.perception import can_reference
from gm.tool_engine.tools.base import Tool


def _words(text: str | None) -> set[str]:
    return set(re.findall(r"[a-z]+", (text or "").lower()))


def matches(fact: NpcFact, act: DialogueAct | None, about: str | None) -> bool:
    """Does this fact answer what the player is doing? The act must be one of the fact's acts. For
    ask_about and ask_for, when the fact lists `about` words, the player's subject must contain one."""
    if act is None or act not in fact.acts:
        return False
    if not fact.about or act not in (DialogueAct.ASK_ABOUT, DialogueAct.ASK_FOR):
        return True
    return bool(_words(about) & {w.lower() for w in fact.about})


def revealed_prices(world: World, state: GameState, name: str) -> set[str]:
    """Items whose price the player has been told by this NPC."""
    definition = world.entities[name]
    entity = state.entities[name]
    assert isinstance(definition, NpcDef) and isinstance(entity, NpcState)
    return {f.reveals_price for f in definition.facts if f.reveals_price and f.id in entity.told}


# Acts after which an NPC may bring up a lead. Not farewell or threats: those end or sour the talk.
LEAD_ACTS = {DialogueAct.GREET, DialogueAct.CHAT, DialogueAct.ASK_ABOUT, DialogueAct.ASK_FOR_HELP,
             DialogueAct.ASK_FOR, DialogueAct.BARGAIN}


def npc_briefing(world: World, state: GameState, name: str, act: DialogueAct | str | None = None,
                 about: str | None = None) -> dict:
    """What the NPC's voice may use for this one reply.

    The engine picks the facts, not a model: greet facts on first meeting, then the facts whose
    dialogue acts (and subject words) match what the player did, and only while their conditions
    hold. Everything else the NPC knows stays out of the prompt, so it cannot leak.
    """
    definition = world.entities[name]
    entity = state.entities[name]
    assert isinstance(definition, NpcDef) and isinstance(entity, NpcState)
    act = DialogueAct(act) if act else None
    first_meeting = not any(m.kind == "said" for m in entity.memory)
    true_now = [f for f in definition.facts if holds(state, f.when, npc=name)]
    untold = [f for f in true_now if f.id not in entity.told]
    share = [f for f in untold if matches(f, act, about) or (first_meeting and DialogueAct.GREET in f.acts)]
    # Leads: when nothing the player asked unlocks anything new, the NPC may bring up one fact that an
    # earlier fact led to, so the conversation moves on without the player guessing the designer's words.
    leads: list[NpcFact] = []
    if not share and act in LEAD_ACTS:
        opened = {target for f in definition.facts if f.id in entity.told for target in f.unlocks}
        leads = [f for f in untold if f.id in opened and not f.secret][:1]
    told = [f for f in true_now if f.id in entity.told]
    return {
        "persona": definition.persona,
        "first_meeting": first_meeting,
        "dialogue": act.value if act else None,
        "about": about,
        "facts_to_share": [f.text for f in share],
        "may_bring_up": [f.text for f in leads],
        "fact_ids": [f.id for f in share + leads],
        "already_told": [f.text for f in told],
        "offers": {item: price for item, price in definition.sells.items() if item in entity.stock},
        "memory": [f"[{m.kind}] {m.text}" for m in entity.memory[-10:]],
    }


class InteractTool(Tool):
    name = "interact"
    Args = InteractArgs
    guide = "Open a gate, or talk to a person, standing on a neighbouring tile."
    use_when = ("The player opens something, says anything to a person, or wants something from a person "
                "(information, advice, an item, a deal). Name the dialogue act; the engine decides what the "
                "person may reveal.")
    avoid_when = ("The target is a monster (use attack), or the player pays or gives an item (use_item). "
                  "Not adjacent yet: move first.")
    examples = [
        ({"target": "gate"}, 'player: "pull the gate open"'),
        ({"target": "merchant", "say": "anything strange lately?", "dialogue": "ask_about", "about": "strange"},
         'player: ask the merchant "anything strange lately?"'),
        ({"target": "merchant", "dialogue": "ask_for", "about": "<item>"},
         'player: "I want the <item>" (wanting what someone has: ask for it, pay nothing)'),
        ({"target": "merchant", "dialogue": "greet"}, 'player: "talk to the merchant" (no words given, so no say)'),
    ]

    def check(self, world: World, state: GameState, actor: str, args: InteractArgs) -> Result:
        if actor != PLAYER:
            return Result.fail(ReasonCode.UNKNOWN_ACTION, f"{actor} cannot interact.")
        target = args.target
        if target not in state.entities or not can_reference(state, actor, target):
            if target in state.player.heard_of:
                return Result.fail(ReasonCode.UNKNOWN_TARGET, f"you have heard of the {target} but have not seen it; "
                                   f"it is said to be in the {state.player.heard_of[target]}.")
            return Result.fail(ReasonCode.UNKNOWN_TARGET, f"You don't know of any '{target}' here.")
        if isinstance(world.entities[target], MonsterDef):
            return Result.fail(ReasonCode.NOT_INTERACTABLE, f"the {target} will not talk. It wants to fight.")
        entity = state.entities[target]
        if not adjacent(state.player.pos, entity.pos):
            return Result.fail(ReasonCode.TARGET_NOT_ADJACENT, f"the {target} is too far away.")
        if isinstance(entity, GateState) and entity.open:
            return Result.fail(ReasonCode.ALREADY_OPEN, "the gate is already open.")
        return Result.success("Interaction is possible.")

    def apply(self, world: World, state: GameState, actor: str, args: InteractArgs, dice: Dice) -> Result:
        target = args.target
        entity = state.entities[target]
        if isinstance(entity, GateState):
            entity.open = True
            return Result.success("The gate swings open.", target=target, opened=True)
        entity = state.entities[target]
        first_meeting = not any(m.kind == "said" for m in entity.memory)
        act = args.dialogue or (DialogueAct.CHAT if args.say and not first_meeting else DialogueAct.GREET)
        return Result.success(
            f"You speak with the {target}.",
            target=target,
            player_said=args.say,
            dialogue=act.value,
            about=args.about,
            briefing=npc_briefing(world, state, target, act, args.about),
        )
