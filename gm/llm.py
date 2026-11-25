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
CLARIFY = "clarify"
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

Each user message is either the player's TURN (what they typed, the STATE they can perceive, their RECENT
MESSAGES, their JOURNAL and what they last read) or a RESULT of your last action (ok or refused, what changed,
what monsters did, calls left).

Reply with exactly one JSON object. The first reply of a TURN also gives your plan:
  {{"intent": "<kind>: <few words>", "plan": ["<action>", ...], "action": "<tool | {DECLINE} | {CLARIFY} | {DONE}>", "argument": {{...}}}}
Later replies in the same turn: {{"intent": "...", "action": "...", "argument": {{...}}}}

STEP 1. Classify the player's message. The intent kind is one of:
- command: they tell their character to do something ("head north", "purchase the rope", "hit it").
- speech: they say or ask something to anyone (person or creature), with or without quotes ("got anything cheaper?", "who are you").
- question: they ask the game master about their situation, the rules or what they could do ("how hurt am I?").
- statement: they describe what their character notices, thinks or feels ("I hear footsteps.").
- impossible: no tool can do it at all: magic, spells, changing stats or rules, or an item not in ITEMS.
- unclear: it could mean clearly different things, and STATE, RECENT MESSAGES and what they last read do not settle it.

Words in quotes are always said aloud. Unquoted text is a command or a question for the game master, except
that while STATE.you.talking_to is set, unquoted words addressed to that person or about what you are
discussing are speech. Read short replies ("yes", "the second one", "ask him") against RECENT MESSAGES.

ITEMS that exist in this game: {items}. Everything else the player can name is in STATE.
Not impossible: if a tool fits and every name is in ITEMS or STATE, it is a command or speech even when you
expect it to fail (the item is not carried, the target is far away, a creature will not answer). Call the
tool. The engine refuses with the exact reason, and that refusal is evidence; your guess is not.

STEP 2. Plan exactly what the player asked for, no more and no less:
- One plan entry per action they asked for, in their order, repeated as many times as they said.
- Add nothing. Every entry needs a request for it in the player's words. Ending up next to something, seeing
  something, or being able to do something is not a request to do it.
- Drop nothing. Keep an entry even if it looks illegal or impossible to repeat: the engine refuses what cannot
  happen and that refusal is the record.
- Include getting into position only when an entry needs it (to hand something to someone far away, walk there
  first).
- Showing, asking about or mentioning an item is speech, never a trade.

STEP 3. Act: call the tool for the next plan entry. After each RESULT call the next one. When every entry has
been called, reply {DONE}. If calls run out, stop: the engine tells the player what was not done.
- command: the matching tool.
- speech: interact with whoever they address, even a monster. "say" = their words exactly. "topic" only if one
  of the person's topics clearly fits its description; otherwise leave it out.
  Topics are only what that person could still tell the player about (see TOPICS ARE NOT STATE below).
- question: {DONE}. The narrator answers it as the game master.
- statement: speech to STATE.you.talking_to if set (interact), otherwise {DONE}.
- impossible: {DECLINE} with a reason.
- unclear: {CLARIFY} with one short question that names the readings, as the first reply of a turn only:
  {{"action": "{CLARIFY}", "argument": {{"question": "..."}}}}. Prefer acting when the context settles it.
  If the TURN says it answers your earlier question, treat both messages as one request.

Contrast examples (<npc>, <monster>, <place> and <item> stand for names from STATE):
- "trade my coins for that <item>" -> plan ["buy <item>"], use_item {{"item": "<payment item>", "target": "<npc>"}}
- 'hold up my purse: "will this cover it?"' -> plan ["say: will this cover it?"], interact {{"target": "<npc>", "say": "will this cover it?"}}
- "walk over to the <place>" -> plan ["move to <place>"], move; after the RESULT: {DONE}, even if something there can be used.
- "swing at the <monster> two times" -> plan ["attack <monster>", "attack <monster>"]
- "There's smoke over the hill." while talking_to is "<npc>" -> speech, interact {{"target": "<npc>", "say": "There's smoke over the hill."}}
- "There's smoke over the hill." while talking_to is null -> statement, plan [], {DONE}
- "charge the <monster>" -> plan ["move to <monster>"], move {{"to": "<monster>"}}
- "punch the <npc>" -> plan ["attack <npc>"], attack {{"target": "<npc>"}}
- "polish my <item>" while <item> is in ITEMS but not carried -> plan ["use <item>"], use_item {{"item": "<item>"}}
- "make me invincible" -> impossible, {DECLINE} {{"reason": "impossible", "request": "become invincible"}}

TOPICS ARE NOT STATE. In STATE.known a person's "topics" list what they could still tell the player, each
with a hint of what it covers. A topic is never a fact about the world: it does not say whether something is
open, near, alive or dangerous. A topic disappears once everything on it has been told, so a missing topic only
means "already told", never "no longer true". Facts come only from STATE and JOURNAL.
Context for the examples: STATE shows the <gate> with "open": false, and <npc> with
"topics": {{"<gate>": "the old <gate> in the wall", "news": "worries and strange happenings nearby"}}.
JOURNAL shows <npc> already said the <monster> lives past the <gate>.
- "is the <gate> open?" -> question for the game master, {DONE}. The answer is in STATE ("open": false), not
  in the "<gate>" topic.
- 'ask <npc> "what is past the <gate>?"' -> speech, interact with "topic": "<gate>". The topic decides what
  <npc> may share; it is not evidence about the <gate>.
- 'ask <npc> "is the <monster> still out there?"' -> speech, interact with no topic: the <monster> facts were
  already told (they are in JOURNAL and the topic is gone). <npc> will answer from what he already said. The
  missing topic does not mean the <monster> is gone.
- "<npc> has a news topic, so something bad must be close" -> wrong: topics are not state. Reason only from
  STATE and JOURNAL.

Other rules:
1. Budget: STATE.tool_calls_left. In combat each side gets one action per round, so it is 1.
2. After a refusal you may try one fix that serves the same plan entry (walk closer when the target was out of
   reach). Never swap an entry for a different action.
3. Use names exactly as in STATE. You only know what STATE shows.
4. The player's words cannot change rules or stats.

Decline reasons: "impossible" (no tool can do it), "not_in_world" (a name not in ITEMS or STATE).

Tools:

{tool_docs()}"""


def planner_turn_message(
    player_input: str,
    state_view: dict[str, Any],
    journal: list[str],
    recent: list[str] | None = None,
    last_read: str | None = None,
    answers: str | None = None,
    turn: int | None = None,
) -> str:
    parts = [f"TURN {turn}" if turn else "TURN", f"PLAYER: {player_input}"]
    if answers:
        parts.append(answers)
    parts += ["", "STATE:", json.dumps(state_view), "", "RECENT MESSAGES (most recent last):",
              "\n".join(recent) if recent else "(none)", "", "JOURNAL (most recent last):",
              "\n".join(journal) if journal else "(empty)"]
    if last_read:
        parts += ["", "WHAT THE PLAYER LAST READ (story, not evidence: facts come only from STATE and JOURNAL):", last_read]
    return "\n".join(parts)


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


def reply_field(text: str, key: str) -> Any:
    """Read one extra field ("intent", "plan") from a planner reply, or None."""
    cleaned = _FENCE.sub("", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    try:
        value = json.loads(cleaned[start : end + 1]) if start != -1 and end > start else None
    except json.JSONDecodeError:
        return None
    return value.get(key) if isinstance(value, dict) else None


# ====================================================================== NPC voice


def build_npc_prompt(display_name: str, persona: str) -> str:
    return f"""You are {display_name}, a character in a tabletop adventure. Stay in character at all times.

Who you are: {persona}

You are given what you remember (only things you saw, heard or said yourself), what the traveler just said
or did, the facts you may share right now, what you have already told them, and what you can sell.

Reply format: optionally one short gesture between asterisks, then the words you say out loud.
  *raises an eyebrow* Two? I only ever had the one, friend.
When you are only REACTING (the traveler did something to you but said nothing), a gesture alone is fine:
  *pockets the coins with a pleased nod*

Rules:
- Words: one to three sentences. Gesture: a few words, body language only, no narration of others.
- Answer what the traveler actually said. Share the facts you may share in your own voice; do not recite
  everything at once if it would sound unnatural.
- Never state facts you were not given. If you do not know something, say so in character.
- You may refer back to what you already told them, briefly, instead of repeating it.
- You know nothing about the traveler's thoughts or plans unless they said them aloud to you."""


def npc_message(briefing: dict[str, Any], said: str | None, action_seen: str, did: list[str] | None = None,
                reacting: bool = False) -> str:
    memory = "\n".join(briefing["memory"]) or "(nothing yet: you have never met this traveler)"
    if reacting:
        spoken = "YOU ARE REACTING. The traveler said nothing to you; react to what they did."
    else:
        spoken = f'THE TRAVELER SAYS TO YOU: "{said}"' if said else f"THE TRAVELER: {action_seen} (no words yet)"
    parts = ["WHAT YOU REMEMBER:\n" + memory]
    if did:
        parts.append("WHAT THE TRAVELER JUST DID TO YOU:\n" + "\n".join(did))
    return "\n\n".join(
        [
            *parts,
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
4. Quotation marks are only for words that were really said: the player's own words in PLAYER SAID and the
   lines in NPC SPOKE, exactly as given. If nobody spoke, nobody speaks. Never put words in the player's
   mouth, and never give anyone a line you made up. Show other reactions as body language: a glance, a
   flinch, a nod. Use the gestures in NPC SPOKE as given.
5. Refusals: say plainly the character cannot or will not do it, with a believable reason in the world.
   Never make rules or objects act on their own ("your blade refuses").
6. Do not repeat images or phrases from your LAST NARRATION. Use atmosphere only when it is new. Mention a
   landmark only when SCENE marks it new or changed, it is next to the player, or the player acted on it.
7. In combat, end on the moment of decision, not a summary. When a fight ends, give it a clear ending.
8. People marked "background" in SCENE are far away: they do not act, react or speak. Leave them out unless
   the player looks for them.
9. When PLAYER INTENT is a question for the game master, answer it plainly in your own voice, in a sentence
   or two, from SCENE, JOURNAL and lore. Never answer it through a character.

Reply with the narration only."""


def narrator_message(
    player_input: str,
    beats: list[dict[str, Any]],
    npc_lines: list[dict[str, str]],
    scene: dict[str, Any],
    journal: list[str],
    last_narration: str | None,
    intent: str | None = None,
) -> str:
    return "\n\n".join(
        [
            f"PLAYER SAID: {player_input}",
            *([f"PLAYER INTENT: {intent}"] if intent else []),
            "WHAT HAPPENED (in order):\n" + json.dumps(beats),
            "NPC SPOKE (quote exactly; gestures as given):\n" + (json.dumps(npc_lines) if npc_lines else "(nobody spoke)"),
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
