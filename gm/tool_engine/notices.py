"""Player-facing system lines, generated from what the engine did.

These are the game's system log, like the combat log in Baldur's Gate: plain,
factual and always shown, whatever the model narrates. They are built by
comparing the state before and after a step, so every tool gets them for free.
"""

from gm.models import (
    PLAYER,
    EquipEffect,
    GameState,
    GateState,
    Mode,
    MonsterDef,
    MonsterState,
    Notice,
    NoticeKind,
    ReasonCode,
    ToolCall,
    World,
)
from gm.tool_engine.perception import monster_condition
from gm.tool_engine.rules import hp_tag


def _attack_line(call: ToolCall) -> str:
    d = call.result.data
    who = "You attack" if call.actor == PLAYER else f"The {call.actor} attacks"
    whom = "you" if d["target"] == PLAYER else f"the {d['target']}"
    roll = f"roll {d['roll']} vs {d['needed']}"
    if d["hit"]:
        return f"{who} {whom}: {roll}, {d['quality']}, {d['damage']} damage."
    return f"{who} {whom}: {roll}, {d['quality']}."


def _initiative_line(initiative: dict[str, int], order: list[str]) -> str:
    rolls = ", ".join(f"{'you' if n == PLAYER else 'the ' + n} {initiative[n]}" for n in order)
    first = "You act first." if order[0] == PLAYER else f"The {order[0]} acts first."
    return f"Combat begins. Initiative: {rolls}. {first} Everyone gets one action per round."


def step_notices(
    world: World,
    before: GameState,
    after: GameState,
    player: ToolCall,
    monsters: list[ToolCall],
    monsters_first: int = 0,
    initiative: dict[str, int] | None = None,
) -> list[Notice]:
    notices: list[Notice] = []

    def add(kind: NoticeKind, text: str) -> None:
        notices.append(Notice(kind=kind, text=text))

    result = player.result
    if not result.ok:
        if result.reason == ReasonCode.MALFORMED_PROPOSAL:
            add(NoticeKind.REFUSAL, "Nothing happened: the game master's request was malformed.")
        else:
            add(NoticeKind.REFUSAL, result.message[:1].upper() + result.message[1:])
        if not monsters:
            return notices  # a refusal passes no time: nothing else happened

    if initiative:
        add(NoticeKind.MODE, _initiative_line(initiative, after.initiative or list(initiative)))

    for name in after.player.known:
        if name not in before.player.known:
            add(NoticeKind.DISCOVERY, f"You spot the {name}.")

    for item in after.player.inventory:
        if item not in before.player.inventory:
            add(NoticeKind.ITEM, f"Obtained: {item}.")
    for item in before.player.inventory:
        if item not in after.player.inventory:
            add(NoticeKind.ITEM, f"Handed over: {item}.")
    if after.player.equipped != before.player.equipped and after.player.equipped:
        add(NoticeKind.ITEM, f"Equipped: {after.player.equipped}.")
    for item in after.player.inventory:
        new_weapon = item not in before.player.inventory and isinstance(world.items[item].effect, EquipEffect)
        if new_weapon and after.player.equipped != item:
            add(NoticeKind.TIP, f"Tip: the {item} is in your pack, not your hand. Draw it before a fight.")

    for name, entity in after.entities.items():
        old = before.entities[name]
        if isinstance(entity, GateState) and isinstance(old, GateState) and entity.open and not old.open:
            add(NoticeKind.WORLD, f"The {name} is now open.")

    sheathed = [i for i in after.player.inventory if isinstance(world.items[i].effect, EquipEffect)]
    fighting = after.mode == Mode.COMBAT or player.proposal.get("action") == "attack"
    if fighting and after.player.equipped is None and sheathed and after.player.hp > 0:
        add(NoticeKind.COMBAT, f"You are fighting bare-handed; your {sheathed[0]} is still sheathed.")

    for call in [*monsters[:monsters_first], player, *monsters[monsters_first:]]:
        if call.result.ok and call.proposal.get("action") == "attack":
            add(NoticeKind.COMBAT, _attack_line(call))

    for name, entity in after.entities.items():
        old = before.entities[name]
        definition = world.entities[name]
        if isinstance(entity, MonsterState) and isinstance(old, MonsterState) and isinstance(definition, MonsterDef):
            was = monster_condition(old.hp, definition.max_hp)
            now = monster_condition(entity.hp, definition.max_hp)
            if now != was:
                add(NoticeKind.COMBAT, f"The {name} is {now.value}." if now.value == "defeated"
                    else f"The {name} looks {now.value}.")

    if after.player.hp != before.player.hp:
        tag = hp_tag(after.player.hp, after.player.max_hp)
        add(NoticeKind.COMBAT, f"Your health: {after.player.hp}/{after.player.max_hp} ({tag.value}).")

    if after.mode != before.mode:
        if after.mode == Mode.COMBAT:
            pass  # announced first, above
        elif after.mode == Mode.EXPLORATION:
            add(NoticeKind.MODE, "Combat is over.")
        elif after.player.hp <= 0:
            add(NoticeKind.MODE, "Defeat. You have fallen.")
        else:
            add(NoticeKind.MODE, "Victory! Every monster has fallen.")
    return notices
