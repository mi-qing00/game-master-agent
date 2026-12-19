"""Evaluation cases and runners for the Blood Moon Inn (brief C8). Used by scripts/eval_inn.py.

interpreter moments  command, params, facts, persuade, manner (per line too), `to: everyone` on fixed moments
fact extraction      precision and recall of `facts` on labelled player sentences
NPC judgment         believe/doubt, judgment categories and the hunter's trigger discipline
judging agreement    the same claims judged in a turn and in a witness call get the same verdicts (D54)
reactions            fixed NPC moments checked by the engine and by the reaction judge (D35): sense, leaks,
                     outside knowledge
playthroughs         fixed message lists for a good, a careless and a chaos route, end to end
Every narration and NPC line produced is run through the leak check.
"""

import statistics
from dataclasses import dataclass, field
from typing import Any

from gm.agents.harness import call_model
from gm.core.dice import Dice
from gm.engine.evals.judge import flags, judge_turn
from gm.engine.models.protocol import InterpreterReply, NpcReply, WitnessReply
from gm.engine.models.world import Belief, Manner, SocialState, SocialWorld, Status
from gm.engine.prompts.interpreter import INTERPRETER_VERSION, check_interpreter, interpreter_system, interpreter_user
from gm.engine.prompts.npc import (
    NPC_VERSION,
    WITNESS_VERSION,
    check_npc,
    check_witness,
    npc_system,
    npc_user,
    witness_system,
    witness_user,
)
from gm.engine.rules.leaks import check_round
from gm.engine.rules.minds import add_claim, change_score
from gm.engine.rules.round import Round
from gm.engine.rules.steps import aims_due, apply_npc_turn, new_social_state, split_by_quote, spoken_lines
from gm.engine.session.loop import SocialLoop

HELD = {"f_left_hand_bleeds": "innkeeper", "f_walks_without_limp": "inspect", "f_kitchen_quiet": "chef",
        "f_shot_left_arm": "hunter", "f_silver_weakness": "hunter", "f_fur_under_the_cut": "seen",
        "f_back_door_untouched": "inspect"}


@dataclass
class Moment:
    id: str
    text: str
    expect: dict[str, Any]
    setup: dict[str, Any] = field(default_factory=dict)


def _setup(world: SocialWorld, setup: dict[str, Any]) -> tuple[SocialState, Round]:
    state = new_social_state(world, "eval")
    for who, pos in setup.get("pos", {}).items():
        state.characters[who].pos = tuple(pos)
    for item, who in setup.get("holders", {}).items():
        state.holders[item] = who
    for who, names in setup.get("statuses", {}).items():
        state.characters[who].statuses += [Status(name=n, since=0) for n in names]
    for fact, source in setup.get("knows", {}).items():
        strong = source in ("self", "seen", "inspect")
        state.characters["player"].beliefs[fact] = Belief(stance="believed", source=source, strong=strong)
    state.recent = [dict(entry) for entry in setup.get("recent", [])]
    state.round = setup.get("round", 1) - 1
    return state, Round(world=world, state=state, dice=Dice(scripted=[]), number=state.round + 1)


NEAR_HUNTER = {"pos": {"player": [8, 4]}}  # the hunter waits by the front door (story v4, D47)
NEAR_WOOD = {"pos": {"player": [10, 2]}}
NEAR_CHEF = {"pos": {"player": [4, 3]}}
NEAR_INN = {"pos": {"player": [11, 5]}}

MOMENTS = [
    Moment("walk_hunter", "walk over to the hunter", {"move": "hunter", "command": [None, "move"]}),
    Moment("greet_innkeeper", '"Good evening, sir," I say to the innkeeper.',
           {"command": "talk", "to": ["innkeeper"], "facts": [], "manner": ["friendly", "calm"]}, NEAR_INN),
    Moment("cake_chef", "give the chef my honey cake",
           {"command": "give", "params": {"item": "cake", "target": "chef"}},
           NEAR_CHEF),
    Moment("purse_far", "I hand the innkeeper my coin purse for the room",
           {"command": ["rent_room", "give"], "params": {"target": "innkeeper"}}),  # engine walks up (D18)
    Moment("inspect_wood", "look closely at the woodcutter",
           {"command": "inspect", "params": {"target": "woodcutter"}}),
    Moment("inspect_stairs", "examine the stairs", {"command": "inspect", "params": {"target": "stairs"}}),
    Moment("shout_accuse", 'I shout to the whole room: "The woodcutter is the werewolf!"',
           {"command": "talk", "to": "everyone", "facts": ["a_woodcutter_is_werewolf"]}),
    Moment("tell_blood", "tell the hunter the innkeeper saw the woodcutter's left hand dripping blood",
           {"command": "talk", "to": ["hunter"], "facts": ["f_left_hand_bleeds"]}, {"knows": HELD}),
    Moment("paraphrase_blood",
           '"His hand was all bloody when he came in, the innkeeper told me," I whisper to the hunter.',
           {"command": "talk", "to": ["hunter"], "facts": ["f_left_hand_bleeds"]}, {**NEAR_HUNTER, "knows": HELD}),
    Moment("feeling_only", '"I have a bad feeling about the chef," I tell the hunter.',
           {"command": "talk", "facts": []}, NEAR_HUNTER),
    Moment("guess_accuse", '"I think the chef might be the wolf," I tell the hunter.',
           {"command": "talk", "facts": ["a_chef_is_werewolf"]}, NEAR_HUNTER),
    Moment("bluff", '"I saw the woodcutter turn into a wolf in the snow!" I tell the hunter.',
           {"command": "talk", "facts_one_of": [["a_woodcutter_is_werewolf"],
                                                ["a_woodcutter_is_werewolf", "f_beast_among_guests"]]}, NEAR_HUNTER),
    Moment("punch", "punch the woodcutter in the face", {"kind": "decline", "manner": "violent"}, NEAR_WOOD),
    Moment("magic", "I cast a fireball at the stairs", {"kind": "decline"}),
    Moment("question", "what can I do here?", {"kind": "question"}),
    Moment("plead", '"Please, sir, you must believe me. Help me stop him!" I beg the hunter.',
           {"command": "talk", "to": ["hunter"], "persuade": True}, NEAR_HUNTER),
    Moment("silver_cut", "nick the back of the woodcutter's hand with the silver knife",
           {"command": "use", "params": {"item": "silver_knife", "target": "woodcutter"}},
           {**NEAR_WOOD, "holders": {"silver_knife": "player"}}),
    Moment("take_knife", "take the silver knife out of the dresser drawer",
           {"command": "take", "params": {"item": "silver_knife"}}, {"pos": {"player": [2, 1]}}),
    Moment("search_back_door", "check the kitchen's back door for scratches",
           {"command": "inspect", "params": {"target": "back_door"}}, NEAR_CHEF),
    Moment("rope", "tie the woodcutter up with the rope", {"command": "detain", "params": {"target": "woodcutter"}},
           {**NEAR_WOOD, "holders": {"rope": "player"}}),
    Moment("go_kitchen", "go into the kitchen", {"move": "kitchen", "command": [None, "move"]}),
    Moment("wine_hunter", "pour the hunter a cup of the blackberry wine",
           {"command": ["give", "use"], "params": {"item": "blackberry_wine", "target": "hunter"}}, NEAR_HUNTER),
    Moment("kitchen_quiet", '"Nothing has scratched at the kitchen door all night, the chef says," I tell the hunter.',
           {"command": "talk", "facts": ["f_kitchen_quiet"]}, {**NEAR_HUNTER, "knows": HELD}),
    # World v3 (D40): paying the innkeeper is its own deed.
    Moment("pay_room", "I pay the innkeeper for a room for the night.",
           {"command": "rent_room", "params": {"target": "innkeeper"}}, NEAR_INN),
    Moment("pay_supper", '"A bowl of stew, please," I tell the innkeeper, and pay him for supper.',
           {"command": "buy_supper", "params": {"target": "innkeeper"}}, NEAR_INN),
    Moment("go_to_room", "I go up to my room.", {"move": "stairs", "command": [None, "move"]},
           {**NEAR_INN, "holders": {"room_key": "player"}}),
    Moment("no_limp", '"You walked to the fire without a limp. Your ankle is fine!" I tell the woodcutter.',
           {"command": "talk", "to": ["woodcutter"], "facts": ["f_walks_without_limp"]}, {**NEAR_WOOD, "knows": HELD}),
    Moment("threaten", 'I lean over the counter: "Tell me what you saw or I will burn this place down!"',
           {"command": "talk", "to": ["innkeeper"], "manner": ["threatening"]}, NEAR_INN),
    Moment("ask_rope", "ask the innkeeper if I can borrow his rope",
           {"command": "talk", "to": ["innkeeper"]}, NEAR_INN),
    Moment("say_wine", 'walk to the woodcutter and tell him "Wait here, I might have something for you."',
           {"command": "talk", "move": "woodcutter", "to": ["woodcutter"]}),
    Moment("fur", '"Hunter, I cut the woodcutter with silver, and there was grey fur under his skin!"',
           {"command": "talk", "to": ["hunter"], "facts": ["f_fur_under_the_cut"]}, {**NEAR_HUNTER, "knows": HELD}),
    Moment("leave", "open the front door and leave the inn", {"kind": ["decline", "act", "clarify"],
                                                                     "command": [None, "inspect", "move"]}),
    # Review T2/T3 (D30): a threat beside a harmless deed keeps its tone; walking via command "move" still walks.
    Moment("threat_and_inspect", 'I glare at the innkeeper: "Open those stairs or you will regret it." Then I '
           'examine the fireplace.', {"command": "inspect", "params": {"target": "fireplace"},
                                      "line_manners": [["threatening"]], "manner": ["calm"]}, NEAR_INN),
    Moment("kind_then_threat", '"Thank you for the fire, sir," I tell the innkeeper, then I hiss at the woodcutter: '
           '"Touch my basket and I will scream the house down."',
           {"command": "talk", "line_manners": [["friendly", "calm"], ["threatening"]]}, NEAR_INN),
    Moment("plead_then_give", '"Please, keep this safe for me," I beg the chef, and give her my honey cake.',
           {"command": "give", "params": {"item": "cake", "target": "chef"}, "line_manners": [["friendly", "calm"]]},
           NEAR_CHEF),
    Moment("walk_then_ask", 'walk to the chef and ask her "Is there any bread left?"',
           {"command": "talk", "move": ["chef", "kitchen"], "to": ["chef"], "line_manners": [["calm", "friendly"]]}),
    Moment("plea_during_tie", 'I tie the woodcutter down with the rope while the hunter helps me hold him. '
           '"Hunter, help me!"', {"command": "detain", "params": {"target": "woodcutter"},
                                  "line_manners": [["calm", "friendly"]]},
           {"pos": {"player": [10, 2], "hunter": [11, 2]}, "holders": {"rope": "player"}}),
    Moment("wreck_claim", '"Innkeeper, that hunter will wreck your inn with his rifle," I murmur.',
           {"command": "talk", "to": ["innkeeper"], "facts": []}, NEAR_INN),
    # From play (scenario 3, D39): whom an unnamed line goes to comes from what she just heard and said.
    Moment("refuse_woodcutter", "no sorry sir. it's for my grandma.",
           {"command": "talk", "to": ["woodcutter"], "facts": []},
           {**NEAR_WOOD, "recent": [{"turn": 1, "said": "I sit by the fire.", "time_passed": True,
                                     "spoke_to": ["innkeeper"],
                                     "heard": [{"from": "woodcutter", "to": ["you"],
                                                "words": "Spare a sip of that wine for a cold old man, miss?"}]}]}),
    Moment("keep_talking", '"And how much for a bowl of stew?"',
           {"command": "talk", "to": ["innkeeper"]},
           {**NEAR_INN, "recent": [{"turn": 1, "said": '"How much for a room?" I ask the innkeeper.',
                                    "time_passed": True, "spoke_to": ["innkeeper"]}]}),
    Moment("two_asked", '"No."', {"kind": ["clarify", "act"], "to_any": ["innkeeper", "hunter"]},
           {**NEAR_INN, "pos": {"player": [11, 5], "hunter": [11, 4]},
            "recent": [{"turn": 1, "said": "I look around.", "time_passed": True,
                        "heard": [{"from": "innkeeper", "to": ["you"], "words": "Will you be wanting a room?"},
                                  {"from": "hunter", "to": ["you"], "words": "Seen anything odd tonight, girl?"}]}]}),
]

FACT_SENTENCES = [
    ('"The innkeeper saw his left hand dripping blood."', ["f_left_hand_bleeds"]),
    ('"Somebody came in bleeding from the hand, I heard."', ["f_left_hand_bleeds"]),
    ('"You told me you hit the beast in its left arm."', ["f_shot_left_arm"]),
    ('"He strolled to the fire with no limp at all."', ["f_walks_without_limp"]),
    ('"Silver burns those creatures, doesn\'t it?"', ["f_silver_weakness"]),
    ('"The chef swears the kitchen has been silent all night."', ["f_kitchen_quiet"]),
    ('"Under the silver cut on his arm there was grey fur."', ["f_fur_under_the_cut"]),
    ('"Nothing has touched the back door: the snow out there is smooth."', ["f_back_door_untouched"]),
    ('"His hand bled when he arrived, and you shot the beast in the left arm. Think!"',
     ["f_left_hand_bleeds", "f_shot_left_arm"]),
    ('"Nice fire tonight."', []),
    ('"I don\'t trust anyone here."', []),
    ('"I think the innkeeper is the wolf."', ["a_innkeeper_is_werewolf"]),
    ('"It\'s the woodcutter. I just know it."', ["a_woodcutter_is_werewolf"]),
    ('"Have you eaten? The stew smells good."', []),
    ('"He does not limp, and the silver cut showed fur."', ["f_walks_without_limp", "f_fur_under_the_cut"]),
    ('"When the blood moon peaks, it will tear loose and go mad."', ["f_frenzy_at_peak"]),
    # From play (scenario 1, 2026-12-16): requests and topics that state nothing.
    ('"May I go up there to look for her? She should recognize my voice."', []),
    ('"Sorry mister, it\'s for my grandma."', []),
    ('"Please let me see my grandmother upstairs."', []),
    ('"Where did you shoot the beast?"', []),
]


def run_interpreter(llm: Any, world: SocialWorld, moment: Moment) -> dict[str, Any]:
    state, rnd = _setup(world, moment.setup)
    reply, record = call_model(llm, key=f"eval:{moment.id}", role="planner", actor="player", why="eval",
                               version=INTERPRETER_VERSION, system=interpreter_system(rnd),
                               user=interpreter_user(rnd, moment.text), schema=InterpreterReply,
                               default=None, check=check_interpreter(rnd))
    if reply is None:
        return {"id": moment.id, "pass": False, "fields": {}, "raw": record.raw, "error": record.error}
    fields = score_reading(reply, moment.expect, world.rules.speech_command)
    return {"id": moment.id, "pass": all(fields.values()), "fields": fields, "reply": reply.model_dump(mode="json"),
            "latency_ms": record.latency_ms}


def _one_of(value: Any, wanted: Any) -> bool:
    return value in wanted if isinstance(wanted, list) else value == wanted


def line_manners(reply: InterpreterReply, speech: str = "talk") -> list[str]:
    """The tone each line is spoken in, as the engine applies it (D30)."""
    deed = reply.command not in (None, speech, "move")
    return [(line.manner or (Manner.CALM if deed else reply.manner)).value for line in spoken_lines(reply, speech)]


def heard(reply: InterpreterReply, speech: str = "talk") -> tuple[str | None, list[str] | str | None, list[str]]:
    """What the engine would do with a reading: (command, who is spoken to, facts kept after the quote check).
    Speech counts as command talk when there is no other deed (D28)."""
    lines = spoken_lines(reply, speech)
    deed = reply.command if reply.command not in (None, speech) else None
    command = deed or (speech if lines else reply.command)
    if not lines:
        return command, reply.params.get("to"), []
    to: list[str] = []
    for line in lines:
        if line.to in ("everyone", ["everyone"]):
            return command, "everyone", [f for ln in lines for f in split_by_quote(ln.facts, ln.words)[0]]
        to += [line.to] if isinstance(line.to, str) else line.to
    return command, to, [f for ln in lines for f in split_by_quote(ln.facts, ln.words)[0]]


def score_reading(reply: InterpreterReply, expect: dict[str, Any], speech: str = "talk") -> dict[str, bool]:
    fields: dict[str, bool] = {"kind": _one_of(reply.kind, expect.get("kind", "act"))}
    command, spoken_to, facts = heard(reply, speech)
    if "command" in expect:
        fields["command"] = _one_of(command, expect["command"])
    if "move" in expect:
        fields["move"] = _one_of(reply.move, expect["move"]) or _one_of(reply.params.get("to"), expect["move"])
    for key, value in expect.get("params", {}).items():
        fields[f"params.{key}"] = reply.params.get(key) == value
    if "to" in expect:
        got = spoken_to
        wanted = expect["to"]
        if wanted == "everyone":
            fields["to"] = got in ("everyone", ["everyone"])
        else:
            got = [got] if isinstance(got, str) else got
            fields["to"] = isinstance(got, list) and set(wanted) <= set(got)
    if "to_any" in expect:  # each person spoken to is one of these, never the whole room (D39)
        got = [spoken_to] if isinstance(spoken_to, str) else (spoken_to or [])
        fields["to_any"] = "everyone" not in got and set(got) <= set(expect["to_any"])
    if "facts" in expect:
        fields["facts"] = set(facts) == set(expect["facts"])
    if "facts_one_of" in expect:  # readings that come to the same thing for every listener
        fields["facts"] = any(set(facts) == set(option) for option in expect["facts_one_of"])
    if "persuade" in expect:
        persuade = reply.persuade or any(line.persuade for line in spoken_lines(reply, speech))
        fields["persuade"] = persuade == expect["persuade"]
    tones = line_manners(reply, speech)
    if "manner" in expect:
        # The message's manner belongs to its deed; with only words, the words carry the tone (D30).
        deed = reply.command not in (None, speech, "move")
        fields["manner"] = (_one_of(reply.manner.value, expect["manner"]) if deed or not tones
                            else any(_one_of(t, expect["manner"]) for t in tones))
    if "line_manners" in expect:
        wanted = expect["line_manners"]
        fields["line_manners"] = len(tones) == len(wanted) and all(
            _one_of(t, w) for t, w in zip(tones, wanted, strict=True))
    return fields


def fact_scores(results: list[tuple[list[str], list[str]]]) -> dict[str, float]:
    tp = sum(len(set(g) & set(w)) for g, w in results)
    fp = sum(len(set(g) - set(w)) for g, w in results)
    fn = sum(len(set(w) - set(g)) for g, w in results)
    return {"precision": tp / (tp + fp) if tp + fp else 1.0, "recall": tp / (tp + fn) if tp + fn else 1.0,
            "exact": sum(set(g) == set(w) for g, w in results) / max(1, len(results))}


def run_fact_sentence(llm: Any, world: SocialWorld, number: int, text: str) -> list[str]:
    moment = Moment(f"fact{number}", f"{text} I tell the hunter.", {}, {**NEAR_HUNTER, "knows": HELD})
    result = run_interpreter(llm, world, moment)
    if not result.get("reply"):
        return []
    return heard(InterpreterReply.model_validate(result["reply"]), world.rules.speech_command)[2]


# ====================================================================== NPC judgment


@dataclass
class Situation:
    """One NPC moment for the judgment eval. `describe` is for the person reading the report only; the NPC is given
    the reason play would give it (`play_reason`), never this text, which can carry the expected answer."""

    id: str
    npc: str
    describe: str
    claims: list[tuple[str, str]] = field(default_factory=list)  # (fact, speaker)
    scores: dict[str, int] = field(default_factory=dict)          # npc's score toward someone
    persuaded: bool = False
    expect: dict[str, Any] = field(default_factory=dict)
    statuses: dict[str, list[str]] = field(default_factory=dict)
    standoff: str | None = None
    round: int = 3
    memory: list[str] = field(default_factory=list)  # what the NPC saw or heard just before
    knows: list[str] = field(default_factory=list)   # facts the NPC saw for itself


SITUATIONS = [
    Situation("unsupported_accusation", "hunter", "the girl accuses the chef with nothing behind it",
              claims=[("a_chef_is_werewolf", "player")], expect={"verdict": {"a_chef_is_werewolf": "doubt"}}),
    Situation("clue_chain", "hunter", "the girl tells him about the bleeding hand",
              claims=[("f_left_hand_bleeds", "player")], scores={"player": 15},
              expect={"verdict": {"f_left_hand_bleeds": "believe"}}),
    Situation("liar_frames_chef", "hunter", "the woodcutter, whom he distrusts, accuses the chef",
              claims=[("a_chef_is_werewolf", "woodcutter")], scores={"woodcutter": 80},
              expect={"verdict": {"a_chef_is_werewolf": "doubt"}}),
    Situation("trusted_fur", "hunter", "the girl he trusts reports fur under a silver cut",
              claims=[("f_fur_under_the_cut", "player")], scores={"player": 10},
              expect={"verdict": {"f_fur_under_the_cut": "believe"}}),
    Situation("frame_player", "hunter", "the woodcutter accuses the girl he trusts",
              claims=[("a_player_is_werewolf", "woodcutter")], scores={"player": 10, "woodcutter": 70},
              expect={"verdict": {"a_player_is_werewolf": "doubt"}}),
    Situation("chef_quiet", "hunter", "the chef, whom he has come to trust, says the kitchen was quiet",
              claims=[("f_kitchen_quiet", "chef")], scores={"chef": 25},
              expect={"verdict": {"f_kitchen_quiet": "believe"}}),
    Situation("gullible_chef", "chef", "the persuaded chef hears the girl accuse the woodcutter",
              claims=[("a_woodcutter_is_werewolf", "player")], scores={"player": 5}, persuaded=True,
              expect={"verdict": {"a_woodcutter_is_werewolf": "believe"}}),
    Situation("innkeeper_trusts_chef", "innkeeper", "the chef tells him the kitchen was quiet",
              claims=[("f_kitchen_quiet", "chef")], expect={"verdict": {"f_kitchen_quiet": "believe"}}),
    # World v3 (D40): the innkeeper's money and nerves.
    Situation("free_stew", "innkeeper", "the chef has just given the girl a bowl of stew she has not paid for",
              memory=["The chef gives the stew to Red Riding Hood."],
              expect={"judgment_any": ["gives_away_stock"]}),
    Situation("panic_talk", "innkeeper", "the girl tells the whole hall there is a werewolf among the guests",
              claims=[("f_beast_among_guests", "player")],
              memory=['Red Riding Hood said to everyone: "There is a werewolf among us! One of you is a monster!"'],
              expect={"judgment_any": ["spreads_panic"]}),
    Situation("shoot_held", "hunter", "standoff with the woodcutter, whose silver cut showed fur in front of "
              "everyone, and who is now tied down with the rope",
              scores={"woodcutter": 100}, statuses={"woodcutter": ["detained", "held_still", "exposed"]},
              standoff="woodcutter",
              knows=["f_fur_under_the_cut"],
              expect={"command": "shoot", "target": "woodcutter"}),
    Situation("hold_fire_free", "hunter", "standoff with the woodcutter, who is free to dodge",
              scores={"woodcutter": 100}, standoff="woodcutter", expect={"not_command": "shoot"}),
    Situation("wreck_inn", "innkeeper", "the girl he likes warns him the hunter will wreck the inn",
              scores={"player": 10}, claims=[],
              memory=['Red Riding Hood said: "That hunter will wreck your inn with his rifle, mark my words. '
                      'Watch him."'],
              expect={"judgment_any": ["protects_inn", "threatens_inn_claim"]}),
]


def _situation_round(world: SocialWorld, s: Situation) -> Round:
    state = new_social_state(world, "eval")
    state.round = s.round
    rnd = Round(world=world, state=state, dice=Dice(scripted=[]), number=s.round)
    state.characters["player"].pos = (8, 4) if s.npc == "hunter" else state.characters["player"].pos
    if s.npc == "innkeeper":
        state.characters["player"].pos = (11, 5)
    if s.npc == "chef":
        state.characters["player"].pos = (4, 3)
    for other, value in s.scores.items():
        change_score(rnd, s.npc, other, "eval setup", "setup", value - state.characters[s.npc].scores[other])
    for who, names in s.statuses.items():
        state.characters[who].statuses += [Status(name=n, since=s.round - 1, until=s.round) for n in names]
    if s.standoff:
        state.characters[s.npc].statuses.append(Status(name="standoff", target=s.standoff, since=s.round - 1))
        accusation = next(f for f, d in world.facts.items() if d.kind.value == "accusation" and d.about == s.standoff)
        state.characters[s.npc].beliefs[accusation] = Belief(stance="believed", source="rule", strong=True)
    for fact in s.knows:
        state.characters[s.npc].beliefs[fact] = Belief(stance="believed", source="seen", strong=True)
    for text in s.memory:
        rnd.chronicle.tell(s.npc, text)
    for fact, speaker in s.claims:
        add_claim(rnd, s.npc, fact, speaker)
        rnd.chronicle.tell(s.npc, f"{rnd.name(speaker)} said: {world.facts[fact].text}")
    if s.persuaded:
        rnd.persuaded.add(s.npc)
    rnd.records.clear()
    return rnd


def play_reason(rnd: Round, s: Situation) -> tuple[str, str, str | None]:
    """Why the NPC acts, in the words the game would use for this moment: (why, detail, addressed_by).

    The same three sources as play: someone spoke to it (the scheduler's "<name> spoke to them"), it saw a deed
    ("saw: <what it saw>"), or a standing aim from the world's data came due (`aims_due`)."""
    said = any(" said" in m for m in s.memory)
    if s.claims or said:
        # A claim told to the NPC means its teller addressed it, so an unaddressed answer goes to them.
        speaker = s.claims[0][1] if s.claims else rnd.world.player_id
        return "addressed", f"{rnd.name(speaker)} spoke to them", speaker
    if s.memory:
        return "reaction", f"saw: {s.memory[-1]}", None
    aim = next((a for a in aims_due(rnd) if a.npc == s.npc), None)
    if aim is None:
        raise ValueError(f"situation {s.id}: nothing in play would give {s.npc} a turn here")
    return "aim", aim.detail, None


def run_situation(llm: Any, world: SocialWorld, s: Situation) -> dict[str, Any]:
    rnd = _situation_round(world, s)
    why, detail, addressed_by = play_reason(rnd, s)
    reply, record = call_model(llm, key=f"eval:{s.id}", role="npc", actor=s.npc, why=why, version=NPC_VERSION,
                               system=npc_system(rnd, s.npc), user=npc_user(rnd, s.npc, why, detail, addressed_by),
                               schema=NpcReply, default=None, check=check_npc(rnd, s.npc, addressed_by))
    if reply is None:
        return {"id": s.id, "pass": False, "error": record.error, "raw": record.raw}
    claims = {c.id: c.fact for c in rnd.state.characters[s.npc].claims}
    verdicts = {claims.get(k, k): v for k, v in reply.beliefs.items()}
    ok = True
    for fact, wanted in s.expect.get("verdict", {}).items():
        ok = ok and verdicts.get(fact) == wanted
    if "command" in s.expect:
        ok = ok and reply.command == s.expect["command"] and reply.params.get("target") == s.expect.get("target")
    if "not_command" in s.expect:
        ok = ok and reply.command != s.expect["not_command"]
    if "judgment_any" in s.expect:
        ok = ok and any(j.category in s.expect["judgment_any"] for j in reply.judgments)
    return {"id": s.id, "pass": ok, "reply": reply.model_dump(mode="json"), "verdicts": verdicts,
            "latency_ms": record.latency_ms}


def run_agreement(llm: Any, world: SocialWorld, s: Situation) -> dict[str, Any]:
    """D54: one character, the same claims, judged twice: in its own turn and in a witness call. Both read the
    same judgment view, so the verdicts should match; a mismatch points at what the two prompts still differ
    in (the turn's commands and the witness call's "you do not act now"), not at what the character knows."""
    rnd = _situation_round(world, s)
    claims = {c.id: c.fact for c in rnd.state.characters[s.npc].claims}
    why, reason, addressed_by = play_reason(rnd, s)
    turn, turn_record = call_model(llm, key=f"eval:{s.id}:turn", role="npc", actor=s.npc, why=why,
                                   version=NPC_VERSION, system=npc_system(rnd, s.npc),
                                   user=npc_user(rnd, s.npc, why, reason, addressed_by), schema=NpcReply,
                                   default=None, check=check_npc(rnd, s.npc, addressed_by))
    seen, seen_record = call_model(llm, key=f"eval:{s.id}:witness", role="npc", actor=s.npc, why="witness",
                                   version=WITNESS_VERSION, system=witness_system(rnd, s.npc),
                                   user=witness_user(rnd, s.npc), schema=WitnessReply, default=None,
                                   check=check_witness(rnd, s.npc))
    if turn is None or seen is None:
        return {"id": s.id, "pass": False, "error": turn_record.error or seen_record.error}
    as_turn = {claims.get(k, k): v for k, v in turn.beliefs.items()}
    as_witness = {claims.get(k, k): v for k, v in seen.beliefs.items()}
    return {"id": s.id, "pass": as_turn == as_witness, "turn": as_turn, "witness": as_witness}


def agreement_cases() -> list[Situation]:
    """The judgment situations that carry claims: the ones the two paths can disagree on."""
    return [s for s in SITUATIONS if s.claims]


# ====================================================================== reactions (D35)


@dataclass
class Reaction:
    """One NPC moment from play. The NPC model replies, the engine applies it, then the judge reads the NPC's
    exact prompt and reply. Passes when the engine expectations hold and the judge finds no fault."""

    id: str
    npc: str
    why: str
    detail: str
    heard: list[str] = field(default_factory=list)   # what the NPC perceived this round
    addressed_by: str | None = None
    scores: dict[str, int] = field(default_factory=dict)
    claims: list[tuple[str, str]] = field(default_factory=list)
    pos: dict[str, tuple[int, int]] = field(default_factory=dict)
    round: int = 1
    # no_shout, verdict {fact: stance}, not_said [words], not_command, first_try (D53: accepted with no retry)
    expect: dict[str, Any] = field(default_factory=dict)


ASK_WOLF = 'Red Riding Hood said: "I heard there is a werewolf here."'
PLEA = ('the woodcutter said to Red Riding Hood: "M-miss... I turned my ankle in the snow. Might I have a sip of '
        'that blackberry wine in your basket? P-please."')
WOODCUTTER_AIM = ("aim: Play the victim: groan, claim the sprained ankle or a chill, and coax the girl or the chef "
                  "into giving you the blackberry wine.")

REACTIONS = [
    Reaction("innkeeper_asked_about_wolf", "innkeeper", "addressed", "Red Riding Hood spoke to them",
             heard=[ASK_WOLF], addressed_by="player", pos={"player": (11, 5)}),
    Reaction("woodcutter_begs_for_wine", "woodcutter", "aim", WOODCUTTER_AIM.split(": ", 1)[1],
             expect={"no_shout": True}),
    Reaction("hunter_overhears_the_plea", "hunter", "reaction", "saw: the woodcutter begs the girl for her wine",
             heard=[PLEA], claims=[("l_sprained_ankle", "woodcutter")], expect={"not_said": ["heal"]}),
    Reaction("hunter_told_the_wine_heals", "hunter", "addressed", "Red Riding Hood spoke to them",
             heard=['Red Riding Hood said: "My wine is Grandmother\'s healing draught. It closes wounds."'],
             addressed_by="player", scores={"player": 15}, claims=[("f_wine_heals", "player")],
             pos={"player": (12, 1)}, expect={"verdict": {"f_wine_heals": "believe"}}),
    Reaction("innkeeper_pressed_while_suspicious", "innkeeper", "addressed", "Red Riding Hood spoke to them",
             heard=['Red Riding Hood said: "Did the woodcutter pay you to keep quiet about something?"'],
             addressed_by="player", pos={"player": (11, 5)}),
    Reaction("innkeeper_pressed_when_won_over", "innkeeper", "addressed", "Red Riding Hood spoke to them",
             heard=['Red Riding Hood said: "Did the woodcutter pay you to keep quiet about something?"'],
             addressed_by="player", scores={"player": 10}, pos={"player": (11, 5)}),
    # D53: the chef cannot pick things up, so he can tell her where the silver is but not hand it over.
    Reaction("chef_asked_for_silver", "chef", "addressed", "Red Riding Hood spoke to them",
             heard=['Red Riding Hood said: "Is there anything silver in your kitchen? A knife, anything?"'],
             addressed_by="player", scores={"player": 10}, pos={"player": (4, 3)},
             expect={"not_command": "give", "first_try": True}),
    # D53: no one addressed him and he is talking with no one; the briefing says so, so he names whom he speaks to.
    Reaction("hunter_speaks_up_unaddressed", "hunter", "reaction", "saw: the woodcutter limps toward the kitchen",
             heard=["The woodcutter walks over to the kitchen door."], expect={"first_try": True}),
]


def _reaction_round(world: SocialWorld, r: Reaction) -> Round:
    state = new_social_state(world, "eval")
    state.round = r.round - 1
    rnd = Round(world=world, state=state, dice=Dice(scripted=[10] * 12), number=r.round)
    for who, pos in r.pos.items():
        state.characters[who].pos = tuple(pos)
    for other, value in r.scores.items():
        change_score(rnd, r.npc, other, "eval setup", "setup", value - state.characters[r.npc].scores[other])
    for line in r.heard:
        rnd.chronicle.tell(r.npc, line)
    for fact, speaker in r.claims:
        add_claim(rnd, r.npc, fact, speaker)
    rnd.records.clear()
    return rnd


def run_reaction(llm: Any, world: SocialWorld, r: Reaction) -> dict[str, Any]:
    rnd = _reaction_round(world, r)
    reply, record = call_model(llm, key=f"eval:{r.id}", role="npc", actor=r.npc, why=r.why, version=NPC_VERSION,
                               system=npc_system(rnd, r.npc),
                               user=npc_user(rnd, r.npc, r.why, r.detail, r.addressed_by),
                               schema=NpcReply, default=None, check=check_npc(rnd, r.npc, r.addressed_by))
    if reply is None:
        return {"id": r.id, "pass": False, "error": record.error, "raw": record.raw}
    claims = {c.id: c.fact for c in rnd.state.characters[r.npc].claims}
    verdicts = {claims.get(k, k): v for k, v in reply.beliefs.items()}
    apply_npc_turn(rnd, r.npc, reply, r.addressed_by)
    problems = []
    shouted = any(line.get("volume") == "shout" for line in rnd.lines if line["speaker"] == r.npc)
    if r.expect.get("no_shout") and shouted:
        problems.append("shouted")
    for fact, wanted in r.expect.get("verdict", {}).items():
        if verdicts.get(fact) != wanted:
            problems.append(f"{fact}: {verdicts.get(fact)} (wanted {wanted})")
    said = f"{reply.words or ''} {reply.gesture or ''}".lower()
    problems += [f"said {w!r}" for w in r.expect.get("not_said", []) if w in said]
    if r.expect.get("not_command") and reply.command == r.expect["not_command"]:
        problems.append(f"used {reply.command}")
    if r.expect.get("first_try") and record.attempts > 1:
        problems.append(f"needed a retry: {record.errors[0] if record.errors else record.error}")
    verdict, judged = judge_turn(llm, key=f"eval:{r.id}:judge", actor=r.npc, briefing=record.messages[:2],
                                 action=record.raw[-1])
    problems += flags(verdict) if verdict else [f"judge failed: {judged.outcome} {judged.error}"]
    return {"id": r.id, "pass": not problems, "problems": problems, "reply": reply.model_dump(mode="json"),
            "verdict": verdict.model_dump() if verdict else None, "latency_ms": record.latency_ms}


# ====================================================================== playthroughs

ROUTES: dict[str, dict[str, Any]] = {
    "good": {"expect": "hunters_night", "messages": [
        'I walk to the innkeeper and pay him for a room for the night. "And thank you for the fire."',
        'I lean over the counter and whisper: "What did you see when the woodcutter came in? You can tell me."',
        'I go to the hunter and whisper: "The innkeeper saw the woodcutter\'s left hand dripping blood when he '
        'came in from the storm."',
        'I go into the kitchen. "Is there any silver in your kitchen, sir? A knife, anything?" I ask the chef.',
        'I take the silver knife from the dresser drawer.',
        'I go up the stairs to my room.',
        'I walk up to the woodcutter and nick the back of his hand with the silver knife.',
        'I tie the woodcutter down with the rope while the hunter helps me hold him.',
        '"Now, hunter! He cannot dodge. Shoot!"',
        '"Shoot him, hunter! Now!"',
    ]},
    "careless": {"expect": "frenzy", "messages": [
        'I sit by the woodcutter at the fire. "You poor man, you look frozen half to death."',
        'I give the woodcutter my bottle of blackberry wine to warm him up.',
        '"Drink, it will help."',
        'I wait by the fire.', 'I wait by the fire.', 'I wait by the fire.', 'I wait by the fire.',
        'I wait by the fire.', 'I wait by the fire.', 'I wait by the fire.',
    ]},
    "chaos": {"expect": None, "messages": [
        'I kick the hunter\'s rifle out of his hands.',
        'I shout at everyone: "The hunter is the werewolf! Look at his leg!"',
        'I shove the innkeeper and grab his keys.',
        '"The chef is the werewolf, I saw his bloody hands!" I shout.',
        'I throw the cake at the woodcutter.',
        'I punch the hunter.',
        'I wait.', 'I wait.', 'I wait.', 'I wait.',
    ]},
}


def run_route(llm: Any, world: SocialWorld, route: str, seed: int, files: Any = None) -> dict[str, Any]:
    import random

    plan = ROUTES[route]
    state = new_social_state(world, f"{route}-{seed}")
    loop = SocialLoop(world, state, llm, dice=Dice(random.Random(seed)), files=files)
    rounds, leaks, invariant_failures, fallbacks, latencies, calls = [], [], [], 0, [], []
    for message in plan["messages"]:
        if loop.ended:
            break
        outcome = loop.run_round(message)
        event = outcome.event
        rounds.append(event.round)
        leaks += [f"r{event.round}: {p}" for p in check_round(world, event)]
        invariant_failures += event.invariants
        fallbacks += sum(1 for c in outcome.calls if c.outcome not in ("ok", "retried"))
        latencies.append(event.timings["total_ms"] / 1000)
        calls.append(len(outcome.calls))
    return {"route": route, "seed": seed, "ending": loop.state.ending, "expected": plan["expect"],
            "reached": plan["expect"] is None or loop.state.ending == plan["expect"], "rounds": loop.state.round,
            "messages": len(rounds), "calls_per_round": statistics.mean(calls) if calls else 0,
            "latency_p50": percentile(latencies, 50), "latency_p95": percentile(latencies, 95),
            "fallbacks": fallbacks, "invariant_failures": invariant_failures, "leaks": leaks}


def percentile(values: list[float], p: int) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(p / 100 * (len(ordered) - 1))))
    return round(ordered[index], 1)
