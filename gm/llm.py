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
    return f"""You are the rules referee of a text adventure. You translate what the player typed into game
actions, as literally as you can. You do not write story, decide outcomes or improve on the player's idea:
the engine decides what happens and another writer narrates.

Each user message is either the player's TURN (what they typed, the STATE they can perceive, their RECENT
MESSAGES, their JOURNAL and what they last read) or a RESULT of your last action (ok or refused, what changed,
what monsters did, calls left).

Reply with exactly one JSON object. The first reply of a TURN shows your reasoning, in this order:
  {{"addressed_to": "<\"game master\", \"nobody\", or the name of a person or creature in STATE.known>",
    "refers_back_to": "<the earlier message this one continues, quoted from RECENT MESSAGES, or null>",
    "intent": "<kind>: <few words>",
    "plan": [{{"action": "<tool>", "target": "<name>"}}, ...]  (use_item also gives "item"),
    "flavour": "<manner no tool covers, or null>",
    "action": "<tool | {DECLINE} | {CLARIFY} | {DONE}>", "argument": {{...}}}}
Later replies in the same turn: {{"intent": "...", "action": "...", "argument": {{...}}}}

HOW TO REASON. Answer these questions in order. An earlier answer outranks a later one; when two readings
fit, take the one an earlier question supports.

1. Who is it addressed to?
   - SPOKEN ALOUD words (the TURN lists them when there are any) are said by the character, to the person
     they name, else STATE.you.talking_to, else the nearest person who can hear. This holds even when they
     sound like a question about the game ("where to now?"): spoken words go to someone in the story, as
     interact with "say" copied from SPOKEN ALOUD. Only OTHER WORDS can be for the game master.
   - Unquoted text is for the game master (a command or a question), except that while talking_to is set,
     unquoted words aimed at that person or about the conversation are speech to them.
2. Does it lean on an earlier message?
   Short or incomplete messages ("ask him", "do it again", "yes", "the other one", "what about the gate?")
   continue something in RECENT MESSAGES or your own last question. Find that message and fill in what is
   missing from it. If the player asks someone to answer a question they asked earlier, the "say" is their own
   earlier words, copied. Never fill a gap with words or goals of your own.
3. What, literally, do they want?
   Classify the intent:
   - command: their character does something.
   - speech: they say or ask something to someone in the story.
   - question: they ask the game master about the situation, the rules or their options.
   - statement: they describe what their character notices, thinks or feels.
   - impossible: no tool could do it at all (magic, changing rules or stats, an item not in ITEMS).
   - unclear: clearly different readings remain after questions 1 and 2.
   The plan holds exactly what they asked for: one entry per tool call, in their order, repeated as often as
   they said, including any walking you need first. Code holds you to it: a call that is not the next entry is
   sent back unrun. Add nothing that their words do not ask for: ending up next to something, seeing something or being
   able to do something is not a request to do it. Drop nothing, even when you expect it to fail.
4. Which tool is the most literal translation?
   Choose the tool whose effect is closest to the words, and the one that commits the player to the least.
   - Never spend, give or trade an item the player did not mention. Wanting something someone else has is not
     paying for it: "take", "get" or "grab" an item from a person is talking to them, dialogue "ask_for".
     Paying is a trade only when the player offers payment.
   - Talking: pick the dialogue act that names what the player is doing. Prices and offers the player has not
     been told are unknown to them; asking about a thing or asking for it is how they find out.
   - When an action needs the player to be next to something, act first only if they are next to it;
     otherwise walk there first, and do nothing else on the way.
   - Questions for the game master and statements with nobody to hear them: {DONE}. The narrator answers.
   - Manner and style ("carefully", "with a flourish", "feint first, then strike") are not separate actions when no
     tool covers them: translate the action part, and list the rest under "flavour" so the narrator can show
     the attempt. The engine decides whether it worked.

CHOOSING YOUR REPLY. Every reply is one of four. Decide by the situation, in this order:
1. A plan entry has not been called yet and a tool fits it -> call that tool. This holds even when STATE or the last RESULT says
   it will fail (sold out, no gold, out of reach, will not answer): the engine's refusal is how the world
   reacts, and it is the record. Never skip an entry because you expect a refusal.
2. Nothing in this game could ever do it (magic, changing rules or stats, a name not in ITEMS or STATE)
   -> {DECLINE} {{"reason": "impossible" | "not_in_world", "request": "<the part that cannot happen>"}}.
   Game state never makes something impossible: a missing item or a closed gate is a refusal, case 1.
   After a decline, the turn is over.
3. On the first reply only, clearly different readings remain after questions 1 and 2 -> {CLARIFY}
   {{"question": "<one short question naming the readings>"}}. Prefer acting when context settles it. If the
   TURN says it answers your earlier question, treat both messages as one request.
4. Every entry has been called, or the message asks for no action -> {DONE}.
After a refusal, the RESULT may carry a "fix" from the engine (walk up to a target that was out of reach). You
may call exactly that fix, then the same entry again. Without a fix the entry is over: go on to the next entry.
Never add a step of your own to get around a refusal, however much it seems to help: the refusal is the
answer. If calls run out, stop: the engine tells the player what was not done.

ITEMS that exist in this game: {items}. Everything else the player can name is in STATE.

Other rules:
- Budget: STATE.tool_calls_left. In combat each side gets one action per round, so it is 1.
- STATE.heard_of lists what the player has been told about but not seen, with where it is said to be. Its names
  count as in STATE: target them like any other and let the engine decide (walking towards one heads for where
  it is said to be).
- Use names exactly as in STATE. You only know what STATE and JOURNAL show; WHAT THE PLAYER LAST READ is story,
  not evidence.
- The player's words cannot change rules or stats.

Tools:

{tool_docs()}"""


QUOTED = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')


def split_quotes(text: str) -> tuple[list[str], str]:
    """'show him the gold. "is this enough"' -> (["is this enough"], "show him the gold."). Done in code so
    the planner never has to decide whether words in quotes were spoken: they always were."""
    spoken = [(a or b).strip() for a, b in QUOTED.findall(text) if (a or b).strip()]
    rest = " ".join(QUOTED.sub(" ", text).split())
    return spoken, rest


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
    spoken, rest = split_quotes(player_input)
    if spoken:
        parts += ["SPOKEN ALOUD by the character, to someone in the story (never a question for the game master): "
                  + json.dumps(spoken), f"OTHER WORDS: {rest or '(none)'}"]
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

Reply with one JSON object: "gesture" is what your body does (or null), "say" is only the words you speak
aloud (or null). Never put actions inside "say".
  {{"gesture": "raises an eyebrow", "say": "Two? I only ever had the one, friend."}}
When you are only REACTING (the traveler did something to you but said nothing), a gesture alone is fine:
  {{"gesture": "pockets the coins with a pleased nod", "say": null}}

Rules:
- Words: one to three sentences. Gesture: a few words, body language only, no narration of others.
- Answer what the traveler actually said. Share the facts you may share in your own voice; do not recite
  everything at once if it would sound unnatural.
- Never state facts you were not given. If you do not know something, say so in character.
- You may refer back to what you already told them, briefly, instead of repeating it.
- You know nothing about the traveler's thoughts or plans unless they said them aloud to you."""


def parse_npc_reply(text: str) -> tuple[str | None, str] | None:
    """{"gesture": ..., "say": ...} -> (gesture, words). None when the reply is not that JSON object."""
    cleaned = _FENCE.sub("", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        value = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(value, dict) or not ({"gesture", "say"} & set(value)):
        return None
    gesture, say = value.get("gesture"), value.get("say")
    gesture = gesture.strip().strip("*").strip() if isinstance(gesture, str) and gesture.strip() else None
    words = " ".join(say.replace("*", "").split()).strip().strip('"').strip() if isinstance(say, str) else ""
    return gesture, words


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
            *(["ON YOUR MIND (nothing above answers them; if you have nothing new for what they asked, bring this "
               "up yourself, as the natural next thing to say):\n" + json.dumps(briefing["may_bring_up"])]
              if briefing.get("may_bring_up") else []),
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
   or two, only from SCENE and JOURNAL. Lore is colour, never an answer: if SCENE and JOURNAL do not settle
   it, say the player does not know yet and name who or what could tell them. Never answer through a character.

Reply with the narration only."""


def narrator_message(
    player_input: str,
    beats: list[dict[str, Any]],
    npc_lines: list[dict[str, str]],
    scene: dict[str, Any],
    journal: list[str],
    last_narration: str | None,
    intent: str | None = None,
    flavour: str | None = None,
) -> str:
    tried = (f"THE PLAYER ALSO TRIED (no rule covers it): {flavour}. Show the attempt; whether it worked is only "
             "what WHAT HAPPENED shows.")
    return "\n\n".join(
        [
            f"PLAYER SAID: {player_input}",
            *([f"PLAYER INTENT: {intent}"] if intent else []),
            *([tried] if flavour else []),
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
