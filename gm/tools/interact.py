from gm.conditions import holds
from gm.dice import Dice
from gm.grid import adjacent
from gm.models import (
    PLAYER,
    GameState,
    GateState,
    InteractArgs,
    MonsterDef,
    NpcDef,
    NpcState,
    ReasonCode,
    Result,
    World,
)
from gm.perception import can_reference
from gm.tools.base import Tool


def npc_briefing(world: World, state: GameState, name: str, topic: str | None) -> dict:
    """What the NPC's voice may use for this one reply.

    Facts are disclosed gradually: greeting facts on first meeting, then only the
    facts of the topic the player asked about, and only while their conditions hold.
    Everything else the NPC knows stays out of the prompt, so it cannot leak.
    """
    definition = world.entities[name]
    entity = state.entities[name]
    assert isinstance(definition, NpcDef) and isinstance(entity, NpcState)
    first_meeting = not any(m.kind == "said" for m in entity.memory)
    wanted = {"greeting"} if first_meeting else set()
    if topic:
        wanted.add(topic)
    true_now = [f for f in definition.facts if holds(state, f.when, npc=name)]
    share = [f for f in true_now if f.topic in wanted and f.id not in entity.told]
    told = [f for f in true_now if f.id in entity.told]
    return {
        "persona": definition.persona,
        "first_meeting": first_meeting,
        "asked_about": topic,
        "facts_to_share": [f.text for f in share],
        "fact_ids": [f.id for f in share],
        "already_told": [f.text for f in told],
        "offers": {item: price for item, price in definition.sells.items() if item in entity.stock},
        "memory": [f"[{m.kind}] {m.text}" for m in entity.memory[-10:]],
    }


class InteractTool(Tool):
    name = "interact"
    Args = InteractArgs
    guide = "Open a gate, or talk to a person, standing on a neighbouring tile."
    use_when = "The player opens something, or says or asks anything to a person, including about items or prices."
    avoid_when = "The target is a monster (use attack) or is not adjacent yet (move first)."
    examples = [
        ({"target": "gate"}, 'player: "pull the gate open"'),
        ({"target": "merchant", "say": "anything strange lately?", "topic": "trouble"},
         'player: ask the merchant "anything strange lately?"'),
        ({"target": "merchant"}, 'player: "talk to the merchant" (no words given, so no say)'),
    ]

    def check(self, world: World, state: GameState, actor: str, args: InteractArgs) -> Result:
        if actor != PLAYER:
            return Result.fail(ReasonCode.UNKNOWN_ACTION, f"{actor} cannot interact.")
        target = args.target
        if target not in state.entities or not can_reference(state, actor, target):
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
        topics = world.topics_of(target)
        topic = args.topic if args.topic in topics else None
        return Result.success(
            f"You speak with the {target}.",
            target=target,
            player_said=args.say,
            topic=topic,
            topic_ignored=args.topic if args.topic and topic is None else None,
            briefing=npc_briefing(world, state, target, topic),
        )
