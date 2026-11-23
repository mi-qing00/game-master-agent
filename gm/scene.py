"""Step 0: the opening scene text, built from saved state by a template.

No model call. Because this text comes straight from state.json, showing it
after a restart proves the game resumed from disk, not from model memory.
"""

from typing import Any


def _describe_entity(item: dict[str, Any]) -> str:
    name, kind = item["name"], item["kind"]
    if kind == "gate":
        label = f"the {name} ({'open' if item['open'] else 'closed'})"
    elif kind == "monster":
        label = f"the {name} ({item['hp_tag']})"
    else:
        label = f"the {name}"

    if item["adjacent"]:
        where = "right next to you"
    elif item["distance"] is not None:
        steps = item["distance"]
        where = f"{steps} step{'' if steps == 1 else 's'} to the {item['direction']}"
    elif item.get("behind_closed_gate"):
        where = f"somewhere to the {item['direction']}, beyond the closed gate"
    else:
        where = f"to the {item['direction']}, out of reach"

    extra = ""
    if kind == "npc" and item.get("sells"):
        goods = ", ".join(f"{i} for {p}" for i, p in item["sells"].items())
        extra = f", selling {goods}"
    return f"- {label}: {where}{extra}."


def describe_scene(observation: dict[str, Any], resumed: bool | None = None) -> str:
    """resumed=False: new-game opening. True: resume opening. None: no opening line."""
    o = observation
    opening = {False: "A new adventure begins.", True: "Welcome back. The game resumes.", None: None}[resumed]
    carry = ", ".join(o["inventory"]) if o["inventory"] else "nothing"
    equipped = o["equipped"] or "nothing"
    lines = [
        *([opening] if opening else []),
        f"Turn {o['turn']}. You are in the {o['zone']}.",
        f"Health {o['hp']}/{o['max_hp']} ({o['hp_tag']}). Attack {o['attack']}.",
        f"You carry: {carry}. Equipped: {equipped}.",
        "Around you:",
        *(_describe_entity(item) for item in o["nearby"]),
    ]
    if o["status"] == "won":
        lines.append("Every monster has fallen. You have won.")
    elif o["status"] == "lost":
        lines.append("You have fallen. The adventure is over.")
    return "\n".join(lines)
