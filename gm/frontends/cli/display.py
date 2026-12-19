"""What the terminal shows while a round runs, at three levels (D44, D43.11, D50). Each level is a live-log
listener (Strategy), so the game loop knows nothing about how much of itself is shown.

    story   the story only: no engine lines while the round runs
    demo    each agent's decision as it is made: who acted and why, what they meant to do (intent) and the
            deed they chose, in plain words; then what the engine allowed or refused, the world rules that
            fired and the ending. Short enough to present, and the point of the demo: the agents' design
    debug   every live record, as it happens (the engine's full trace)

Colors (D50). An agent that plays a character prints in that character's color; the interpreter in teal,
a hue no character may have; the engine, the narrator and the round lines stay dim, refusals bold.

    ✓ The Hunter       aim          4.2 s  keep the Woodcutter from running
                                           → levels the rifle at the Woodcutter and orders them not to move
      engine  ✓ The Hunter: detain
"""

from typing import Any

from gm.core.live import ENGINE, NOTICE, format_record
from gm.engine.models.world import SocialWorld
from gm.engine.rules.commands import describe
from gm.frontends.cli import terminal as term

LEVELS = ("story", "demo", "debug")
ROLES = {"planner": "interpreter", "npc": "npc", "narrator": "narrator"}
MARK = {"ok": "✓", "retried": "↺", "default": "✗", "timeout": "✗", "error": "✗"}
QUIET_COMMANDS = ("talk", "move")  # shown as the agent's choice; an engine line would only repeat it
WHO_W, WHY_W = 16, 12
INDENT = "  "
COLUMN = " " * (2 + WHO_W + 1 + WHY_W + 1 + 4 + 4)  # where the intent starts: mark, who, why, "4.2 s  "


class StoryPrinter:
    def __init__(self, world: SocialWorld | None = None) -> None:
        self.world = world

    def __call__(self, record: dict[str, Any]) -> None:
        return None


class DebugPrinter:
    """Every record but notices and saves (the player sees those after the round); an agent's calls in its
    character's color."""

    def __init__(self, world: SocialWorld | None = None) -> None:
        self.world = world

    def __call__(self, record: dict[str, Any]) -> None:
        source = record["source"]
        if source in (NOTICE, "save"):
            return
        actor = (record.get("data") or {}).get("actor")
        color = _color_of(self.world, actor) if source in ROLES else None
        role = "header" if source == "turn" else "error" if source == ENGINE and "REFUSED" in record["text"] else "log"
        for line in format_record(record).split("\n"):
            print(term.log_block(INDENT + line, color) if color else term.log(INDENT + line, role), flush=True)


class DemoPrinter:
    """Each agent's decision in plain words, and the engine's answer."""

    def __init__(self, world: SocialWorld | None = None) -> None:
        self.world = world

    def __call__(self, record: dict[str, Any]) -> None:
        entry = self.entry(record)
        if entry:
            text, color, bold = entry
            block = term.log_block(text, color, indent=INDENT, hanging=INDENT + COLUMN)
            print(term.paint(block, "error") if bold else block, flush=True)

    def entry(self, record: dict[str, Any]) -> tuple[str, str | None, bool] | None:
        """(text, the character color to print it in or None for dim, bold) for a record, or None to skip."""
        source, data = record["source"], record.get("data") or {}
        if source in ROLES:
            return self._call(source, data)
        if source == "attempt":
            return self._attempt(data)
        if source == ENGINE:
            return self._engine(data.get("record") or {})
        if source == "turn" and "model_calls" in data:
            return f"── {data['model_calls']} model calls, {data['seconds']:.1f} s", None, False
        return None

    def line(self, record: dict[str, Any]) -> str | None:
        entry = self.entry(record)
        return entry[0] if entry else None

    # ------------------------------------------------------------------ agent calls

    def _call(self, source: str, data: dict[str, Any]) -> tuple[str, str | None, bool]:
        outcome, actor = data.get("outcome", "ok"), data.get("actor", "")
        why = data.get("why", "").split(":")[0]
        who = ROLES[source] if source != "npc" else self._name(actor)
        reason = why if source == "npc" else ""
        head = (f"{MARK.get(outcome, '?')} {who[:WHO_W]:<{WHO_W}} {reason[:WHY_W]:<{WHY_W}} "
                f"{data.get('latency_ms', 0) / 1000:4.1f} s  ")
        color = "interpreter" if source == "planner" else _color_of(self.world, actor) if source == "npc" else None
        if outcome not in ("ok", "retried"):
            # D53: each refused attempt was shown as it happened; a timeout or error had none.
            shown = "" if data.get("errors") else f"{outcome}: {_short(data.get('error'))}; "
            return head + f"{shown}nothing was done", color, True
        text = head + self._decision(source, actor, why, data.get("decision") or {}, data.get("summary", ""))
        if outcome == "retried" and not data.get("errors"):
            text += f"\n{COLUMN}(sent back once: {_short(data.get('error'))})"  # a record from before D53
        return text, color, False

    def _attempt(self, data: dict[str, Any]) -> tuple[str, str | None, bool]:
        """A refused attempt, as it happens (D53): who, which attempt, and the problem it was sent back with."""
        source, actor = data.get("role", ""), data.get("actor", "")
        who = ROLES.get(source, source) if source != "npc" else self._name(actor)
        color = "interpreter" if source == "planner" else _color_of(self.world, actor) if source == "npc" else None
        then = "refused again" if data.get("final") else "sent back"
        return (f"↺ {who[:WHO_W]:<{WHO_W}} {then:<{WHY_W}}       {_short(data.get('problem'), 200)}",
                color, bool(data.get("final")))

    def _decision(self, source: str, actor: str, why: str, d: dict[str, Any], summary: str) -> str:
        if source == "narrator":
            return summary
        if source == "planner":
            kind = d.get("kind", "act")
            if kind != "act":
                return f"{kind}: {d.get('question') or d.get('reason') or d.get('intent', '')}"
            player = self.world.player_id if self.world else actor
            return self._intent_and_deed(player, d, said=len(d.get("lines") or []))
        if why == "witness":
            return self._witness(d)
        return self._intent_and_deed(actor, d, said=1 if d.get("words") else 0)

    def _intent_and_deed(self, actor: str, d: dict[str, Any], said: int) -> str:
        deeds = []
        if d.get("move"):
            deeds.append(self._deed(actor, "move", {"to": d["move"]}))
        if d.get("command"):
            deeds.append(self._deed(actor, d["command"], d.get("params") or {}))
        elif said and d.get("to"):
            deeds.append(self._deed(actor, self.world.rules.speech_command if self.world else "talk",
                                    {"to": d["to"]}))  # D53: an NPC's words name their listener
        elif said:
            deeds.append("speaks" if said == 1 else f"speaks ({said} lines)")
        intent = d.get("intent") or "(no intent given)"
        return f"{intent}\n{COLUMN}→ " + (", then ".join(deeds) if deeds else "does nothing")

    def _deed(self, actor: str, verb: str, params: dict[str, Any]) -> str:
        """The chosen command in words, from the world's describe template, without the actor's name."""
        world = self.world
        cid = world.command_id(actor, verb) if world and actor in world.characters else None
        if world is None or cid is None:
            return verb
        if verb == world.rules.speech_command:
            to = params.get("to") or []
            if to == "everyone" or to == ["everyone"]:
                return "speaks to everyone"
            return "speaks to " + (", ".join(world.name_of(t) for t in to) if isinstance(to, list) else str(to))
        text = describe(world, world.commands[cid], actor,
                        {k: v for k, v in params.items() if isinstance(v, (str, list))})
        name = world.name_of(actor)
        return text[len(name):].lstrip() if text.startswith(name) else text

    def _witness(self, d: dict[str, Any]) -> str:
        """One character's witness call (D54): its verdicts and judgments, counted."""
        beliefs = list((d.get("beliefs") or {}).values())
        judged = [f"{self._name(j.get('toward', ''))} {j.get('category', '').replace('_', ' ')}"
                  for j in d.get("judgments") or []]
        parts = [f"{beliefs.count(v)} claim{'s' if beliefs.count(v) != 1 else ''} {done}"
                 for v, done in (("believe", "believed"), ("doubt", "doubted")) if beliefs.count(v)]
        parts += [f"judges: {', '.join(judged)}"] if judged else []
        return "watches: " + ("; ".join(parts) if parts else "nothing changes")

    # ------------------------------------------------------------------ the engine's answer

    def _engine(self, r: dict[str, Any]) -> tuple[str, str | None, bool] | None:
        kind = r.get("kind")
        if kind == "verdict" and not r.get("ok"):
            return (f"  engine  ✗ refused {self._name(r['actor'])}: {r['command']}, {_short(r.get('message'))}",
                    None, True)
        if kind == "verdict" and r.get("command") not in QUIET_COMMANDS:
            return f"  engine  ✓ {self._name(r['actor'])}: {r['command']}", None, False
        if kind == "rule" and "who" not in r:
            return f"  rule    {r['rule'].replace('_', ' ')}", None, False
        if kind == "ending":
            ending = self.world.endings.get(r["ending"]) if self.world else None
            return f"  ending  {ending.title if ending else r['ending']}", None, True
        return None

    def _name(self, handle: str) -> str:
        if not self.world or not handle:
            return handle
        name = self.world.name_of(handle)
        return name[:1].upper() + name[1:]


def _color_of(world: SocialWorld | None, actor: str | None) -> str | None:
    if world is None or not actor or actor not in world.characters:
        return None
    return world.characters[actor].color


def _short(text: Any, limit: int = 90) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def printer(level: str, world: SocialWorld | None = None) -> Any:
    return {"story": StoryPrinter, "demo": DemoPrinter, "debug": DebugPrinter}[level](world)
