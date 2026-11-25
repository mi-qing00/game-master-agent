"""Role-specific views of the game. Each role gets only what it needs.

planner_view    compact and mechanical: positions as distances, stock and known prices, budget
result_payload  what changed after one action, instead of resending the whole state
narrator_scene  what the player perceives, in describable terms, with appearances
story_beats     what happened this turn, as structured beats (never the engine's wording)
"""

import json
from typing import Any

from gm.models import PLAYER, NpcDef, Step, World

# ---------------------------------------------------------------- planner


def planner_view(observation: dict[str, Any], tool_calls_left: int) -> dict[str, Any]:
    o = observation
    known = []
    for item in o["nearby"]:
        entry = {k: v for k, v in item.items() if k not in ("zone",)}
        known.append(entry)
    return {
        "mode": o["mode"],
        "tool_calls_left": tool_calls_left,
        "you": {
            "zone": o["zone"],
            "health": f"{o['hp']}/{o['max_hp']}",
            "wielding": o["wielding"],
            "carrying": o["inventory"],
            "talking_to": o.get("talking_to"),
        },
        "known": known,
        "heard_of": {name: f"not seen; said to be in the {zone}" for name, zone in o.get("heard_of", {}).items()},
        "zones": o["zones"],
    }


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, inner in value.items():
            out.update(_flatten(inner, f"{prefix}.{key}" if prefix else str(key)))
        return out
    if isinstance(value, list) and value and all(isinstance(v, dict) and "name" in v for v in value):
        return _flatten({v["name"]: v for v in value}, prefix)
    return {prefix: value}


def view_changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, str]:
    """{"you.wielding": '"bare hands" -> "sword"', ...} for every field that changed."""
    old, new = _flatten(before), _flatten(after)
    changes = {}
    for key in sorted(set(old) | set(new)):
        if key == "tool_calls_left" or old.get(key) == new.get(key):
            continue
        changes[key] = f"{json.dumps(old.get(key))} -> {json.dumps(new.get(key))}"
    return changes


def result_payload(step: Step, before_view: dict[str, Any], after_view: dict[str, Any]) -> dict[str, Any]:
    result = step.player.result
    data = {k: v for k, v in result.data.items() if k != "briefing"}
    return {
        "ok": result.ok,
        "reason": result.reason,
        "message": result.message,
        "data": data,
        "monsters": [f"{c.actor}: {c.result.message}" for c in step.monsters],
        "changes": view_changes(before_view, after_view),
        "tool_calls_left": after_view["tool_calls_left"],
    }


# ---------------------------------------------------------------- narrator


def narrator_scene(world: World, observation: dict[str, Any], include_atmosphere: bool,
                   last: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """What the narrator may describe. People outside the player's zone are "background": seen, but
    too far to take part, and left out entirely during combat. "new" marks things that appeared or
    changed since the last narration, so fixed landmarks are not described again every turn."""
    o = observation
    in_sight = []
    for item in o["nearby"]:
        if not item["visible"]:
            continue
        definition = world.entities[item["name"]]
        far = item.get("zone") != o["zone"] and not item.get("adjacent")
        if far and isinstance(definition, NpcDef) and o["mode"] == "combat":
            continue
        entry: dict[str, Any] = {"name": item["name"], "kind": item["kind"]}
        if far and isinstance(definition, NpcDef):
            entry["background"] = True
        if last is not None:
            before = last.get(item["name"])
            keys = ("visible", "open", "condition", "adjacent")
            if before is None or any(before.get(k) != item.get(k) for k in keys):
                entry["new"] = True
        if isinstance(definition, NpcDef) and item.get("met"):
            entry["called"] = definition.display_name
        appearance = getattr(definition, "appearance", "")
        if appearance:
            entry["looks"] = appearance
        for key in ("condition", "open", "adjacent", "direction"):
            if key in item:
                entry[key] = item[key]
        in_sight.append(entry)
    scene = {
        "where": o["zone"],
        "mode": o["mode"],
        "you": {"health": o["hp_tag"], "wielding": o["wielding"], "carrying": o["inventory"]},
        "in_sight": in_sight,
    }
    if include_atmosphere and o.get("atmosphere"):
        scene["atmosphere"] = o["atmosphere"]
    return scene


def _margin(roll: int, needed: int, hit: bool) -> str:
    gap = roll - needed
    if hit:
        return "overwhelming" if roll >= 20 else ("clean" if gap >= 6 else "barely")
    return "fumbled" if roll == 1 else ("narrowly" if gap >= -3 else "badly")


def _monster_beat(monster: Any) -> dict[str, Any]:
    m = monster.result.data
    if monster.proposal.get("action") == "attack" and monster.result.ok:
        return {"what": f"the {monster.actor} attacks you", "outcome": "hit" if m["hit"] else "miss",
                "how": _margin(m["roll"], m["needed"], m["hit"]), "you_now": m.get("target_hp_tag")}
    if monster.result.ok:
        return {"what": f"the {monster.actor} moves", "towards": "you", "now_adjacent": m.get("arrived")}
    return {"what": f"the {monster.actor} hesitates"}


def story_beats(world: World, steps: list[Step]) -> list[dict[str, Any]]:
    """What happened, as facts for the narrator to dramatise. No engine sentences, no numbers."""
    beats: list[dict[str, Any]] = []
    for step in steps:
        call, result = step.player, step.player.result
        action = call.proposal.get("action")
        argument = call.proposal.get("argument", {})
        before, after = step.state_before, step.state_after
        if step.initiative:
            order = after.initiative or list(step.initiative)
            beats.append({"what": "a fight begins", "first": "you" if order[0] == PLAYER else f"the {order[0]}"})
        for monster in step.monsters[: step.monsters_first]:
            beats.append(_monster_beat(monster))
        if not result.ok:
            beat = {"what": "refused", "attempt": f"{action} {json.dumps(argument)}", "why": result.message}
            if action == "decline":
                beat = {"what": "cannot happen", "request": argument.get("request"), "why": result.message}
            beats.append(beat)
            for monster in step.monsters[step.monsters_first:]:
                beats.append(_monster_beat(monster))
            continue
        if action == "move":
            beats.append({"what": "you move", "towards": argument.get("to") or argument.get("direction"),
                          "arrived": result.data.get("arrived"), "now_in": result.data.get("zone") or "doorway"})
        elif action == "attack":
            d = result.data
            beats.append({"what": "you attack", "target": d["target"], "with": before.player.equipped or "bare hands",
                          "outcome": "hit" if d["hit"] else "miss", "how": _margin(d["roll"], d["needed"], d["hit"]),
                          "target_now": d.get("target_condition")})
        elif action == "use_item":
            d = result.data
            if "received" in d:
                beats.append({"what": "you trade", "with": d["target"], "gave": d["gave"], "got": d["received"]})
            else:
                beats.append({"what": "you ready an item", "item": d.get("equipped")})
        elif action == "interact":
            d = result.data
            if d.get("opened"):
                beats.append({"what": "you open", "target": d["target"]})
            else:
                beats.append({"what": "you talk", "to": d["target"], "you_said": d.get("player_said"),
                              "doing": d.get("dialogue"), "about": d.get("about")})
        for monster in step.monsters[step.monsters_first:]:
            beats.append(_monster_beat(monster))
        for name in after.player.known:
            if name not in before.player.known:
                beats.append({"what": "you notice", "who": name})
        if after.mode != before.mode and not step.initiative:
            beats.append({"what": "situation", "now": {"combat": "a fight begins", "exploration": "the fight is over",
                                                      "ended": "the adventure is over"}[after.mode.value]})
        if after.player.equipped is None and after.mode == "combat":
            sheathed = [i for i in after.player.inventory if hasattr(world.items[i].effect, "attack_bonus")]
            if sheathed:
                detail = f"your {sheathed[0]} is still sheathed; you fight with your fists"
                beats.append({"what": "note", "detail": detail})
    return beats
