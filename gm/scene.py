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
    if kind == "npc" and item.get("offers"):
        goods = ", ".join(f"{i} for {p}" for i, p in item["offers"].items())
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
        f"Turn {o['turn']}. You are in the {o['zone']}." + (" You are in combat." if o["mode"] == "combat" else ""),
        f"Health {o['hp']}/{o['max_hp']} ({o['hp_tag']}). Attack {o['attack']}.",
        f"You carry: {carry}. Equipped: {equipped}.",
        "Around you:",
        *(_describe_entity(item) for item in o["nearby"]),
        *o.get("atmosphere", []),
    ]
    if o["status"] == "won":
        lines.append("Every monster has fallen. You have won.")
    elif o["status"] == "lost":
        lines.append("You have fallen. The adventure is over.")
    return "\n".join(lines)
