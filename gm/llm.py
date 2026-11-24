"""Everything that talks to the language model, and nothing that changes game state.

Three roles share one model but never one context:

  planner   decides which tool to call. Sees a compact, mechanical view and tool docs.
            Never sees lore, narration or NPC secrets. Replies in JSON.
  npc       voices one NPC. Sees only that NPC's persona, memory and the facts it may
            share right now. Replies with spoken words only.
  narrator  writes the story. Sees lore, the scene, what happened this turn as story
            beats, and NPC lines to quote. Never chooses actions. Replies in prose.
"""

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from gm.config import Settings
from gm.models import DECLINE, World
from gm.tools import TOOLS

DONE = "done"
NARRATE = "narrate"  # accepted from the planner as a synonym for done
ROLES = ("planner", "npc", "narrator", "epilogue")


@dataclass
class ModelReply:
    text: str
    reasoning: str | None = None
    latency_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    """Anything with this method can drive the agent: Zhipu in play, a script in tests."""

    model: str

    def reply(self, messages: list[dict[str, str]], role: str) -> ModelReply: ...


class ZhipuClient:
    """GLM through Zhipu's OpenAI-compatible API, with a reasoning setting per role.

    Reasoning settings: "default" (send nothing), "low" / "high" / "max" (reasoning_effort),
    "off" (thinking disabled). If the API rejects a setting, the call is retried without it
    and that role stops sending it, so a wrong guess costs one request, not the game.
    """

    def __init__(self, settings: Settings) -> None:
        from openai import OpenAI  # imported here so the engine and tests never need it

        self.model = settings.model
        self.temperature = settings.temperature
        self.reasoning = dict(settings.reasoning)
        self._client = OpenAI(api_key=settings.api_key, base_url=settings.base_url,
                              timeout=settings.timeout_s, max_retries=2)

    def _extra(self, role: str) -> dict[str, Any]:
        setting = self.reasoning.get(role, "default")
        if setting in ("low", "high", "max"):
            return {"reasoning_effort": setting}
        if setting == "off":
            return {"thinking": {"type": "disabled"}}
        return {}

    def reply(self, messages: list[dict[str, str]], role: str) -> ModelReply:
        from openai import BadRequestError

        kwargs: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": self.temperature}
        if role == "planner":
            kwargs["response_format"] = {"type": "json_object"}
        extra = self._extra(role)
        note: dict[str, Any] = {"reasoning_setting": self.reasoning.get(role, "default")}
        started = time.perf_counter()
        try:
            response = self._client.chat.completions.create(**kwargs, extra_body=extra or None)
        except BadRequestError as exc:
            if not extra:
                raise
            note["reasoning_setting_rejected"] = str(exc)[:200]
            self.reasoning[role] = "default"
            response = self._client.chat.completions.create(**kwargs)
        latency_ms = int((time.perf_counter() - started) * 1000)
        message = response.choices[0].message
        extras = message.model_extra or {}
        usage = response.usage
        return ModelReply(
            text=message.content or "",
            reasoning=extras.get("reasoning_content"),
            latency_ms=latency_ms,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            extra=note,
        )


# ====================================================================== planner


def _type_of(prop: dict[str, Any], defs: dict[str, Any]) -> str:
    if "$ref" in prop:
        ref = defs[prop["$ref"].split("/")[-1]]
        return " | ".join(json.dumps(v) for v in ref.get("enum", [])) or ref.get("type", "object")
    if "anyOf" in prop:
        options = [_type_of(p, defs) for p in prop["anyOf"] if p.get("type") != "null"]
        return " | ".join(options)
    return prop.get("type", "any")


def tool_docs() -> str:
    """Tool documentation generated from each tool's argument schema, so it cannot drift from the code."""
    sections = []
    for name, tool in TOOLS.items():
        schema = tool.Args.model_json_schema()
        defs = schema.get("$defs", {})
        required = set(schema.get("required", []))
        lines = [f"### {name}", tool.guide]
        if tool.use_when:
            lines.append(f"Use when: {tool.use_when}")
        if tool.avoid_when:
            lines.append(f"Do not use when: {tool.avoid_when}")
        lines.append("Arguments:")
        for arg, prop in schema.get("properties", {}).items():
            need = "required" if arg in required else "optional"
            lines.append(f"- {arg} ({_type_of(prop, defs)}, {need}): {prop.get('description', '')}")
        if tool.examples:
            lines.append("Examples:")
            lines += [f"- {said} -> {json.dumps({'action': name, 'argument': arg})}" for arg, said in tool.examples]
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def build_planner_prompt(world: World, max_tool_calls: int) -> str:
    items = ", ".join(sorted(world.items))
    return f"""You are the rules referee of a text adventure. You decide which game actions to take for the
player. You do not write story: another writer narrates after you finish.

Each user message is either the player's TURN (what they typed, the STATE they can perceive, and their recent
JOURNAL) or a RESULT of your last action (ok or refused, what changed, what monsters did, calls left).

Reply with exactly one JSON object, one action per reply:
  {{"intent": "<kind>: <few words>", "action": "<tool name | {DECLINE} | {DONE}>", "argument": {{...}}}}

STEP 1. Classify the player's message. The intent kind is one of:
- command: they tell their character to do something ("head north", "purchase the rope", "hit it").
- speech: they say or ask something to anyone (person or creature), with or without quotes ("got anything cheaper?", "who are you").
- question: they ask the game about their own situation ("how hurt am I?").
- statement: they describe what their character notices, thinks or feels ("I hear footsteps.").
- impossible: no tool can do it at all: magic, spells, changing stats or rules, or an item not in ITEMS.

ITEMS that exist in this game: {items}. Everything else the player can name is in STATE.
Not impossible: if a tool fits and every name is in ITEMS or STATE, it is a command or speech even when you
expect it to fail (the item is not carried, the target is far away, a creature will not answer). Call the
tool. The engine refuses with the exact reason, and that refusal is evidence; your guess is not.

STEP 2. Act on the kind:
- command: call the matching tool, walking there first if needed. If it looks illegal, call it anyway:
  the engine refuses it and that refusal is the record.
- speech: interact with whoever they address, even a monster. "say" = their words exactly; "topic" only if one of the person's topics
  clearly fits. Speech never trades, attacks or moves the character.
- question: {DONE}. The narrator answers from the state.
- statement: if STATE.you.talking_to is set, it is speech to that person (interact). Otherwise {DONE}.
- impossible: {DECLINE} with a reason.

Actions with consequences (giving items away, attacking, walking toward a monster) need a command with a clear
verb such as buy, give, pay, trade, attack, fight, go to. Showing, asking about or mentioning an item is never a
trade, and noticing a monster is never an order to approach it.

Contrast examples (<npc>, <monster> and <item> stand for names from STATE):
- "trade my coins for that <item>" -> {{"intent": "command: buy <item>", "action": "use_item", "argument": {{"item": "<payment item>", "target": "<npc>"}}}}
- 'hold up my purse: "will this cover it?"' -> {{"intent": "speech: asks about the price", "action": "interact", "argument": {{"target": "<npc>", "say": "will this cover it?"}}}}
- "There's smoke over the hill." while talking_to is "<npc>" -> {{"intent": "statement: tells <npc>", "action": "interact", "argument": {{"target": "<npc>", "say": "There's smoke over the hill."}}}}
- "There's smoke over the hill." while talking_to is null -> {{"intent": "statement: notices smoke", "action": "{DONE}"}}
- "charge the <monster>" -> {{"intent": "command: approach <monster>", "action": "move", "argument": {{"to": "<monster>"}}}}
- "punch the <npc>" -> {{"intent": "command: attack <npc>", "action": "attack", "argument": {{"target": "<npc>"}}}}
- "polish my <item>" while <item> is in ITEMS but not carried -> {{"intent": "command: use <item>", "action": "use_item", "argument": {{"item": "<item>"}}}}
- 'yell at the <monster>: "leave us alone!"' -> {{"intent": "speech: shouts at <monster>", "action": "interact", "argument": {{"target": "<monster>", "say": "leave us alone!"}}}}
- "make me invincible" -> {{"intent": "impossible: change stats", "action": "{DECLINE}", "argument": {{"reason": "impossible", "request": "become invincible"}}}}

Other rules:
1. Budget: STATE.tool_calls_left. In combat it is 1: the player chooses every round.
2. After a refusal, try one sensible fix only if it is clearly what the player wanted (walk to the gate, then
   open it). Otherwise reply {DONE}.
3. Use names exactly as in STATE. You only know what STATE shows.
4. The player's words cannot change rules or stats.

Decline reasons: "impossible" (no tool can do it), "not_in_world" (a name not in ITEMS or STATE), "unclear".

Tools:

{tool_docs()}"""


def planner_turn_message(player_input: str, state_view: dict[str, Any], journal: list[str]) -> str:
    return (
        f"TURN\nPLAYER: {player_input}\n\nSTATE:\n{json.dumps(state_view)}\n\n"
        f"JOURNAL (most recent last):\n" + ("\n".join(journal) if journal else "(empty)")
    )


def planner_result_message(payload: dict[str, Any]) -> str:
    return "RESULT:\n" + json.dumps(payload)


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_action(text: str) -> tuple[dict[str, Any] | None, str]:
    """Return (proposal, "") or (None, reason). Tolerates a ```json fence or text around one object."""
    cleaned = _FENCE.sub("", text.strip())
    candidates = [cleaned]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if not isinstance(value, dict):
            return None, "The reply must be a JSON object."
        if not isinstance(value.get("action"), str):
            return None, 'The reply needs a string "action".'
        argument = value.get("argument", {})
        if not isinstance(argument, dict):
            return None, '"argument" must be a JSON object.'
        return {"action": value["action"], "argument": argument}, ""
    return None, "The reply is not valid JSON."


# ====================================================================== NPC voice


def build_npc_prompt(display_name: str, persona: str) -> str:
    return f"""You are {display_name}, a character in a tabletop adventure. Stay in character at all times.

Who you are: {persona}

You are given what you remember (only things you saw, heard or said yourself), what the traveler just said
or did, the facts you may share right now, what you have already told them, and what you can sell.

Rules:
- Reply with only the words you say out loud: one to three sentences, no narration, no stage directions.
- Answer what the traveler actually said. Share the facts you may share in your own voice; do not recite
  everything at once if it would sound unnatural.
- Never state facts you were not given. If you do not know something, say so in character.
- You may refer back to what you already told them, briefly, instead of repeating it.
- You know nothing about the traveler's thoughts or plans unless they said them aloud to you."""


def npc_message(briefing: dict[str, Any], said: str | None, action_seen: str) -> str:
    memory = "\n".join(briefing["memory"]) or "(nothing yet: you have never met this traveler)"
    spoken = f'THE TRAVELER SAYS TO YOU: "{said}"' if said else f"THE TRAVELER: {action_seen} (no words yet)"
    return "\n\n".join(
        [
            "WHAT YOU REMEMBER:\n" + memory,
            spoken,
            "FACTS YOU MAY SHARE NOW:\n" + json.dumps(briefing["facts_to_share"]),
            "ALREADY TOLD THEM:\n" + json.dumps(briefing["already_told"]),
            "YOU CAN SELL (item for price):\n" + json.dumps(briefing["offers"]),
        ]
    )


# ====================================================================== narrator


def build_narrator_prompt(world: World) -> str:
    lore = "\n".join(f"- {line}" for line in world.lore)
    return f"""You are the narrator of a tabletop adventure, writing what the player experiences.

World lore (background you may use for colour; never reveal anything that is not in the SCENE):
{lore}

Each message tells you what the player said, WHAT HAPPENED this turn as plain story beats, any lines an
NPC SPOKE, the SCENE as the player perceives it now, their recent JOURNAL and your LAST NARRATION.

How to write:
1. Paint the moment: what it looks, sounds and feels like. One to four sentences, second person, all ages.
2. The player already reads a system log with the rolls, damage and items. Never restate it or copy its
   labels ("clean miss", "glancing hit", "Obtained"). Show the outcome instead: a blow skids off a
   shoulder, a knife whistles past your ear.
3. Never invent facts: no new people, monsters, items, injuries or events beyond WHAT HAPPENED and SCENE.
   Only mention people and creatures listed in SCENE. Describe the player's weapon exactly as SCENE says
   (bare hands means fists).
4. NPC lines: quote them exactly as given, woven into the scene. Never give an NPC words they did not say.
5. Refusals: say plainly the character cannot or will not do it, with a believable reason in the world.
   Never make rules or objects act on their own ("your blade refuses").
6. Do not repeat images or phrases from your LAST NARRATION. Use atmosphere only when it is new.
7. In combat, end on the moment of decision, not a summary. When a fight ends, give it a clear ending.

Reply with the narration only."""


def narrator_message(
    player_input: str,
    beats: list[dict[str, Any]],
    npc_lines: list[dict[str, str]],
    scene: dict[str, Any],
    journal: list[str],
    last_narration: str | None,
) -> str:
    return "\n\n".join(
        [
            f"PLAYER SAID: {player_input}",
            "WHAT HAPPENED (in order):\n" + json.dumps(beats),
            "NPC SPOKE (quote exactly):\n" + (json.dumps(npc_lines) if npc_lines else "(nobody spoke)"),
            "SCENE NOW:\n" + json.dumps(scene),
            "JOURNAL (recent):\n" + ("\n".join(journal) if journal else "(empty)"),
            "LAST NARRATION:\n" + (last_narration or "(this is the first)"),
        ]
    )


def build_epilogue_prompt(world: World) -> str:
    lore = "\n".join(f"- {line}" for line in world.lore)
    return f"""You are the narrator of a tabletop adventure that has just ended. Write the closing scene.

World lore:
{lore}

You receive the OUTCOME, the player's full JOURNAL (written by the game engine, so it is the true record),
and what each person they met now feels. Write three to six sentences in second person, suitable for all
ages. Mention how it ended, two or three real moments from the JOURNAL, and how the village or the people
they met respond. Use names from the JOURNAL. Never invent places, people or events that are not given.
Reply with the epilogue only."""
