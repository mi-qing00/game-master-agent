"""v5 behaviour from the fourth playtest: the player-knowledge model, dialogue acts, the planner's
reasoning fields and the small fixes."""

import pytest
from pydantic import ValidationError

from gm.models.event import WorldEvent
from gm.tool_engine.agent import split_gesture
from gm.tool_engine.engine import observe
from gm.tool_engine.evals import CASES, _asks, _no_spending, judge
from gm.tool_engine.prompts import build_narrator_prompt, build_planner_prompt
from gm.tool_engine.tools.interact import npc_briefing
from gm.tool_engine.witness import render
from tests.conftest import NEXT_TO_MERCHANT, move_to
from tests.test_agent import call, done, make_agent


def at_merchant(s):
    move_to(s, "player", NEXT_TO_MERCHANT)


def merchant_view(world, state):
    return next(i for i in observe(world, state)["nearby"] if i["name"] == "merchant")


# ---------------------------------------------------------------- what the player knows


def test_asking_for_the_sword_reveals_the_price_and_takes_nothing(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [
        call("interact", target="merchant", dialogue="ask_for", about="sword"), done(),
        "*taps the blade* Not free, friend. Your gold for it.", "Odo shakes his head.",
    ], prepare=at_merchant)
    assert merchant_view(world, agent.state)["prices"] == {}

    outcome = agent.run_turn("get the sword")
    assert "sword_offer" in outcome.event.dialogue[0].facts_given
    assert agent.state.player.inventory == ["gold"], "asking is not buying"
    assert merchant_view(world, agent.state)["prices"] == {"sword": "gold"}, "now the player knows the price"
    npc = llm.messages_for("npc")[0][1]["content"]
    assert "The traveler asks you for the sword." in npc, "Odo sees what the player did, even without words"


def test_appearance_does_not_show_a_sword_that_may_be_sold(world):
    assert "sword" not in world.entities["merchant"].appearance


def test_render_of_wordless_acts(world):
    def text(dialogue, about=None):
        event = WorldEvent(actor="player", action="talk", target="merchant", pos=(0, 0), zone="village",
                           detail={"say": None, "dialogue": dialogue, "about": about})
        return render(world, event, "merchant")

    assert text("ask_for", "sword") == "The traveler asks you for the sword."
    assert text("ask_for_help") == "The traveler asks you for advice."
    assert text("greet") == "The traveler starts talking to you."


# ---------------------------------------------------------------- the planner


def test_planner_reasoning_fields_are_recorded(world, tmp_path):
    first = {"addressed_to": "merchant", "refers_back_to": '"what do i do next?"',
             "intent": "speech: repeat the question to Odo", "plan": ["ask Odo what to do next"],
             **call("interact", target="merchant", say="what do i do next?", dialogue="ask_for_help")}
    agent, _ = make_agent(world, tmp_path, [first, done(), "Get a blade first.", "Odo points at his stall."],
                          prepare=at_merchant)
    lines = []
    agent.live.listeners.append(lambda record: lines.append(record.get("text", "")))
    agent.run_turn("ask Odo")
    assert any("refers back to" in line and "what do i do next" in line for line in lines)
    assert "help_arm" in agent.state.entities["merchant"].told, "advice follows progress: arm yourself"


def test_planner_is_not_asked_again_after_a_decline(world, tmp_path):
    agent, llm = make_agent(world, tmp_path, [call("decline", reason="impossible", request="become all-powerful"),
                                              "You cannot."])
    agent.run_turn("make me super powerful")
    assert len(llm.messages_for("planner")) == 1


def test_planner_prompt_teaches_reasoning_not_cases(world):
    prompt = build_planner_prompt(world, 3)
    assert "HOW TO REASON" in prompt and "addressed_to" in prompt and "refers_back_to" in prompt
    assert "TOPICS" not in prompt
    for case in CASES:
        if case.kind in ("literal", "context"):
            assert case.player_input.strip('"').lower() not in prompt.lower(), f"eval sentence in prompt: {case.name}"


def test_planner_state_has_no_npc_secrets(world, state):
    item = merchant_view(world, state)
    assert set(item) >= {"on_display", "prices"} and "offers" not in item and "topics" not in item


# ---------------------------------------------------------------- small fixes


def test_only_a_leading_gesture_is_a_gesture():
    assert split_gesture("*nods* Fine blade.") == ("nods", "Fine blade.")
    assert split_gesture("Draw it *before* any fight.") == (None, "Draw it before any fight.")
    assert split_gesture("*grins* Draw it *before* you go.") == ("grins", "Draw it before you go.")


def test_narrator_answers_questions_from_scene_not_lore(world):
    prompt = build_narrator_prompt(world)
    assert "only from SCENE and JOURNAL" in prompt and "Lore is colour, never an answer" in prompt


# ---------------------------------------------------------------- the eval checks arguments


def test_eval_judges_arguments_as_well_as_actions():
    case = next(c for c in CASES if c.name == "get the sword")
    ask = [{"action": "interact", "argument": {"target": "merchant", "dialogue": "ask_for", "about": "sword"}}]
    buy = [{"action": "use_item", "argument": {"item": "gold", "target": "merchant"}}]
    chat = [{"action": "interact", "argument": {"target": "merchant", "dialogue": "chat"}}]
    assert judge(case, "interact", ask)
    assert not judge(case, "use_item", buy)
    assert not judge(case, "interact", chat), "right tool, wrong dialogue act"
    assert _asks("ask_for_help", say_has="next")(
        [{"action": "interact", "argument": {"dialogue": "ask_for_help", "say": "What do I do next?"}}])
    assert not _no_spending(buy)


def test_held_out_cases_exist_for_every_new_rule():
    held = [c for c in CASES if c.held_out]
    assert len(held) >= 4 and {c.kind for c in held} >= {"literal", "context"}


# ---------------------------------------------------------------- v5.1: linked facts and secrets


def _met(state):
    from gm.models.state import MemoryEntry
    entity = state.entities["merchant"]
    entity.memory = [MemoryEntry(turn=1, kind="said", text="Odo's the name.")]
    entity.told = ["intro", "sword_teaser", "sword_offer"]
    return entity


def test_a_told_fact_leads_to_the_next_without_keywords(world, state):
    """Playtest 5, turn 3: "why do i need it?" matched no new sword fact. The price fact leads to the
    goblin, the goblin leads to the gate, and the gate to the village."""
    entity = _met(state)
    chain = []
    for _ in range(3):
        briefing = npc_briefing(world, state, "merchant", "ask_about", "sword")
        assert briefing["facts_to_share"] == [], "nothing new matches the sword"
        assert len(briefing["may_bring_up"]) == 1, "one lead at a time"
        chain += briefing["fact_ids"]
        entity.told += briefing["fact_ids"]
    assert chain == ["goblin_raids", "gate_shut", "village_fear"]


def test_a_matching_answer_comes_before_any_lead(world, state):
    _met(state)
    briefing = npc_briefing(world, state, "merchant", "ask_about", "the gate")
    assert briefing["fact_ids"] == ["gate_shut"] and briefing["may_bring_up"] == []


def test_no_leads_on_farewell_or_threats(world, state):
    _met(state)
    assert npc_briefing(world, state, "merchant", "farewell")["fact_ids"] == []
    assert npc_briefing(world, state, "merchant", "threaten")["fact_ids"] == []


def test_a_secret_is_never_a_lead_and_can_wait_for_an_earlier_fact(world_data):
    from gm.models import World
    from gm.tool_engine.storage import new_state

    facts = world_data["entities"]["merchant"]["facts"]
    facts.append({"id": "hidden_key", "acts": ["ask_about"], "about": ["key"], "secret": True,
                  "text": "He keeps a spare gate key under the stall.", "when": {"npc_told": "gate_shut"}})
    world = World.model_validate(world_data)
    state = new_state(world, "x")
    entity = _met(state)
    assert "hidden_key" not in npc_briefing(world, state, "merchant", "ask_about", "key")["fact_ids"], \
        "the gate must come up first"
    entity.told += ["goblin_raids", "gate_shut", "village_fear"]
    assert "hidden_key" not in npc_briefing(world, state, "merchant", "chat")["fact_ids"], "never volunteered"
    assert npc_briefing(world, state, "merchant", "ask_about", "a key")["fact_ids"] == ["hidden_key"]

    facts[0]["unlocks"] = ["hidden_key"]
    with pytest.raises(ValidationError, match="secret"):
        World.model_validate(world_data)


def test_every_fact_can_be_reached(world):
    """Coverage: each fact is a greeting, has an act that needs no subject, or is led to by another fact."""
    for name, entity in world.entities.items():
        if not hasattr(entity, "facts"):
            continue
        led_to = {t for f in entity.facts for t in f.unlocks}
        for fact in entity.facts:
            open_act = any(a not in ("ask_about", "ask_for") for a in fact.acts) or not fact.about
            assert open_act or fact.id in led_to or fact.secret, f"{name}.{fact.id} needs a keyword to reach"


# ---------------------------------------------------------------- v5.1: replies checked in code


def test_a_decline_without_request_is_completed_not_malformed(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [{"addressed_to": "game master", "intent": "impossible: superman",
                                             "plan": [], "action": "decline", "argument": {"reason": "impossible"}},
                                            "You are only yourself."])
    outcome = agent.run_turn("i am superman")
    result = outcome.event.steps[0].player.result
    assert result.reason == "declined" and result.data["request"] == "i am superman"


def test_a_first_reply_without_reasoning_is_sent_back_once(world, tmp_path):
    bare = {"action": "move", "argument": {"to": "merchant"}}
    agent, llm = make_agent(world, tmp_path, [bare, call("move", to="merchant"), done(), "You walk over."])
    agent.run_turn("walk to the merchant")
    assert "CHECK: The first reply of a turn must give" in llm.all_text("planner")
    assert len(agent.state.journal) == 1, "the action ran once, after the corrected reply"


def test_spoken_words_are_split_out_in_code():
    from gm.core.llm import split_quotes
    from gm.tool_engine.prompts import planner_turn_message

    assert split_quotes('lean on the stall. "any advice?"') == (["any advice?"], "lean on the stall.")
    assert split_quotes("“what now?”") == (["what now?"], "")
    message = planner_turn_message('"what do i do next?"', {}, [])
    assert 'SPOKEN ALOUD by the character' in message and '["what do i do next?"]' in message


def test_spoken_words_left_undelivered_are_sent_back_once(world, tmp_path):
    def talking(s):
        at_merchant(s)
        s.talking_to = "merchant"
    agent, llm = make_agent(world, tmp_path, [
        done(), call("interact", target="merchant", say="what do i do next?", dialogue="ask_for_help"), done(),
        "Get a blade.", "Odo points at the stall."], prepare=talking)
    outcome = agent.run_turn('"what do i do next?"')
    assert "can hear them" in llm.all_text("planner")
    assert "help_arm" in outcome.event.dialogue[0].facts_given


def test_prompt_says_how_to_choose_between_the_four_replies(world):
    prompt = build_planner_prompt(world, 3)
    assert "CHOOSING YOUR REPLY" in prompt and "Never skip an entry because you expect a refusal" in prompt
    assert "Game state never makes something impossible" in prompt


def test_flavour_reaches_the_narrator(world, tmp_path):
    first = {**call("move", to="merchant"), "flavour": "whistling a tune"}
    agent, llm = make_agent(world, tmp_path, [first, done(), "You stroll over, whistling."])
    agent.run_turn("whistle a tune and walk to the merchant")
    assert "THE PLAYER ALSO TRIED (no rule covers it): whistling a tune" in llm.all_text("narrator")


def test_new_game_opens_with_the_written_intro_and_goal(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [])
    opening = agent.opening_scene()
    assert opening.startswith(world.intro) and f"Goal: {world.goal}" in opening
    assert "price unknown" not in opening and "On the stall: a sword" in opening
