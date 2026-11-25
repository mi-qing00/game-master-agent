"""Step 0 and the epilogue fallback: text built from state by templates, no model call.

Because the opening text comes straight from state.json, showing it after a
restart proves the game resumed from disk, not from model memory. It uses the
same observation the model gets, so it never reveals anything unseen.
"""

from typing import Any


def _describe_entity(item: dict[str, Any]) -> str:
    name, kind = item["name"], item["kind"]
    if not item["visible"]:
        return f"- the {name}: out of sight, but you know it is there."
    if kind == "gate":
        label = f"the {name} ({'open' if item['open'] else 'closed'})"
    elif kind == "monster":
        label = f"the {name} ({item['condition']})"
    else:
        label = f"the {name}"

    if item["adjacent"]:
        where = "right next to you"
    elif item["distance"] is not None:
        steps = item["distance"]
        where = f"{steps} step{'' if steps == 1 else 's'} to the {item['direction']}"
    else:
        where = f"to the {item['direction']}, out of reach"

    extra = ""
    if kind == "npc" and item.get("on_display"):
        # In-world: what is on the stall, and a price only once the player has been told it.
        prices = item.get("prices", {})
        goods = ", ".join(f"a {i} (yours for your {prices[i]})" if i in prices else f"a {i}"
                          for i in item["on_display"])
        extra = f". On the stall: {goods}"
    return f"- {label}: {where}{extra}."


HOW_TO_PLAY = (
    "How to play: type what you do in plain words. Put words your character says aloud in quotes, "
    '(for example: ask Odo "what do you sell?"). Anything without quotes is an action, or a question '
    "for the game master. If your meaning is unclear, the game master will ask."
)


def describe_scene(observation: dict[str, Any], resumed: bool | None = None, intro: str = "",
                   goal: str = "") -> str:
    """resumed=False: new-game opening (the world's hand-written intro, if any). True: resume opening.
    None: no opening line. The goal is shown with either opening."""
    o = observation
    opening = {False: intro or "A new adventure begins.", True: "Welcome back. The game resumes.", None: None}[resumed]
    if opening and goal:
        opening += f"\n\nGoal: {goal}\n"
    carry = ", ".join(o["inventory"]) if o["inventory"] else "nothing"
    equipped = o["equipped"] or "nothing"
    lines = [
        *([opening] if opening else []),
        (f"Turn {o['turn']}. " if o["turn"] else "") + f"You are in the {o['zone']}."
        + (" You are in combat." if o["mode"] == "combat" else ""),
        f"Health {o['hp']}/{o['max_hp']} ({o['hp_tag']}). Attack {o['attack']}.",
        f"You carry: {carry}. Equipped: {equipped}.",
        "Around you:",
        *(_describe_entity(item) for item in o["nearby"]),
        *(f"- the {name}: not seen yet; said to be in the {zone}." for name, zone in o.get("heard_of", {}).items()),
        *o.get("atmosphere", []),
    ]
    if o["status"] == "won":
        lines.append("Every monster has fallen. You have won.")
    elif o["status"] == "lost":
        lines.append("You have fallen. The adventure is over.")
    return "\n".join(lines)


CARD_WIDTH = 56


def _bar(value: int, maximum: int, width: int = 10) -> str:
    filled = round(width * value / maximum) if maximum else 0
    return "#" * filled + "." * (width - filled)


def state_card(observation: dict[str, Any]) -> str:
    """The /state command: the character sheet and surroundings as a framed card."""
    o = observation
    inner = CARD_WIDTH - 4

    def row(text: str = "") -> str:
        return f"| {text[:inner]:<{inner}} |"

    title = f" {o['mode'].upper()} · turn {o['turn']} · {o['zone']} "
    top = "+" + title.center(CARD_WIDTH - 2, "-") + "+"
    rule = "+" + "-" * (CARD_WIDTH - 2) + "+"
    lines = [top,
             row(f"Health  [{_bar(o['hp'], o['max_hp'])}] {o['hp']}/{o['max_hp']} {o['hp_tag']}"),
             row(f"Attack  {o['attack']}    Wielding {o['wielding']}"),
             row(f"Pack    {', '.join(o['inventory']) or 'empty'}")]
    if o.get("talking_to"):
        lines.append(row(f"Talking with the {o['talking_to']}"))
    lines += [rule, row("Around you")]
    for item in o["nearby"]:
        first, *more = _wrap(_describe_entity(item)[2:], inner - 4)
        lines += [row("  " + first), *(row("    " + part) for part in more)]
    if not o["nearby"]:
        lines.append(row("  nothing you know of"))
    for hint in o.get("atmosphere", []):
        lines += [rule, *(row(part) for part in _wrap(hint, inner))]
    lines.append(rule)
    return "\n".join(lines)


def _wrap(text: str, width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        if len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return [*lines, line] if line else lines
