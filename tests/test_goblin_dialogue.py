"""The goblin game's dialogue and narration (v4 to v5.2 playtests): gestures and spoken words, invented quotes
and their rewrite, dialogue acts and leads, NPC replies as JSON, and what reaches the narrator.
"""

import pytest
from pydantic import ValidationError

from gm.models.event import WorldEvent
from gm.tool_engine.agent import split_gesture, strip_quotes
from gm.tool_engine.checks import check_event, invented_quotes
from gm.tool_engine.prompts import build_narrator_prompt, build_npc_prompt, parse_npc_reply
from gm.tool_engine.tools.interact import npc_briefing
from gm.tool_engine.witness import render
from tests.conftest import NEXT_TO_MERCHANT, at_merchant, move_to
from tests.test_agent import call, done, make_agent


def _met(state):
    from gm.models.state import MemoryEntry
    entity = state.entities["merchant"]
    entity.memory = [MemoryEntry(turn=1, kind="said", text="Odo's the name.")]
    entity.told = ["intro", "sword_teaser", "sword_offer"]
    return entity


def test_a_gesture_alone_is_not_recorded_as_speech(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("use_item", item="gold", target="merchant"), done(),
                                            "*pockets the coins with a nod*", "Done."], prepare=at_merchant)
    outcome = agent.run_turn("buy the blade")
    assert outcome.event.dialogue[0].line == "" and outcome.event.dialogue[0].gesture == "pockets the coins with a nod"
    assert not any(e.text.startswith("Odo said") for e in agent.state.journal)


# ---------------------------------------------------------------- the dialogue guard


def test_invented_quotes_are_found_and_real_ones_pass():
    said = ["what do i need the sword for?", "Goblins, friend, goblins! Sharp enough for the job."]
    text = ('You ask, "what do I need the sword for?" Odo grins. "Goblins, friend, goblins!" '
            'Then he adds, "Mind how you swing that, goblins bite back."')
    assert invented_quotes(text, said) == ["Mind how you swing that, goblins bite back."]
    assert invented_quotes('He calls you "friend".', said) == [], "short quotes are ignored"


def test_narration_with_invented_dialogue_is_rewritten_once(world, tmp_path):
    bad = 'You draw the blade. Odo steps back. "Steady on, it is bought and paid for!"'
    agent, llm = make_agent(world, tmp_path, [call("use_item", item="sword"), done(), bad,
                                              "You draw the blade. Odo steps back, hands raised."],
                            prepare=lambda s: (at_merchant(s), setattr(s.player, "inventory", ["sword"])))
    outcome = agent.run_turn("draw the sword")
    assert outcome.narration == "You draw the blade. Odo steps back, hands raised."
    assert outcome.trace[-2]["invented_quotes"] == ["Steady on, it is bought and paid for!"]
    assert "CHECK FAILED" in llm.messages_for("narrator")[1][-1]["content"]


def test_if_the_rewrite_still_invents_the_sentence_is_removed(world, tmp_path):
    bad = 'You draw the blade. "Careful with that thing, friend!" Odo says.'
    agent, _ = make_agent(world, tmp_path, [call("use_item", item="sword"), done(), bad, bad],
                          prepare=lambda s: setattr(s.player, "inventory", ["sword"]))
    outcome = agent.run_turn("draw the sword")
    assert outcome.narration == "You draw the blade."


def test_the_checker_reports_invented_dialogue(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [done(), 'Odo leans in: "The gate is where they slip in."',
                                            'Odo leans in: "The gate is where they slip in."'], prepare=at_merchant)
    event = agent.run_turn("what now").event
    findings = [f for f in check_event(world, event) if f.check == "invented dialogue"]
    assert findings == [], "the guard already removed it before logging"
    event.narration = 'Odo leans in: "The gate is where they slip in."'
    assert [f.check for f in check_event(world, event)] == ["invented dialogue"]


def test_split_gesture_and_strip_quotes():
    assert split_gesture("*nods slowly* Fine blade.") == ("nods slowly", "Fine blade.")
    assert split_gesture('"Fine blade."') == (None, "Fine blade.")
    assert strip_quotes('A. "Made up words here." B.', ["Made up words here."]) == "A. B."


def test_questions_for_the_game_master_are_flagged_to_the_narrator(world, tmp_path):
    first = {"addressed_to": "game master", "intent": "question: what to do next", "plan": [], "action": "done"}
    agent, llm = make_agent(world, tmp_path, [first, "The gate is your way forward."], prepare=at_merchant)
    agent.run_turn("what do i do next?")
    assert "PLAYER INTENT: question: what to do next (a question for the game master)" in llm.all_text("narrator")


def test_render_of_wordless_acts(world):
    def text(dialogue, about=None):
        event = WorldEvent(actor="player", action="talk", target="merchant", pos=(0, 0), zone="village",
                           detail={"say": None, "dialogue": dialogue, "about": about})
        return render(world, event, "merchant")

    assert text("ask_for", "sword") == "The traveler asks you for the sword."
    assert text("ask_for_help") == "The traveler asks you for advice."
    assert text("greet") == "The traveler starts talking to you."


# ---------------------------------------------------------------- small fixes


def test_only_a_leading_gesture_is_a_gesture():
    assert split_gesture("*nods* Fine blade.") == ("nods", "Fine blade.")
    assert split_gesture("Draw it *before* any fight.") == (None, "Draw it before any fight.")
    assert split_gesture("*grins* Draw it *before* you go.") == ("grins", "Draw it before you go.")


def test_narrator_answers_questions_from_scene_not_lore(world):
    prompt = build_narrator_prompt(world)
    assert "only from SCENE and JOURNAL" in prompt and "Lore is colour, never an answer" in prompt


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


def test_flavour_reaches_the_narrator(world, tmp_path):
    first = {**call("move", to="merchant"), "flavour": "whistling a tune"}
    agent, llm = make_agent(world, tmp_path, [first, done(), "You stroll over, whistling."])
    agent.run_turn("whistle a tune and walk to the merchant")
    assert "THE PLAYER ALSO TRIED (no rule covers it): whistling a tune" in llm.all_text("narrator")


# ---------------------------------------------------------------- J: NPC replies as JSON


def test_npc_json_keeps_gestures_out_of_speech():
    """Playtest 6, turn 7: a second gesture in the middle of the line was recorded as speech."""
    reply = '{"gesture": "wipes his brow", "say": "Next you march to the cave. I\'d come, but someone minds the shop."}'
    assert parse_npc_reply(reply) == ("wipes his brow", "Next you march to the cave. I'd come, but someone minds the shop.")
    assert parse_npc_reply('{"gesture": "nods", "say": null}') == ("nods", "")
    assert parse_npc_reply("*nods* Fine blade.") is None, "not JSON: the old parser takes over"
    assert '"gesture"' in build_npc_prompt("Odo", "a trader")


def test_an_old_style_npc_reply_still_works(world, tmp_path):
    agent, _ = make_agent(world, tmp_path, [call("interact", target="merchant", say="hi"), done(),
                                            "*waves* Hello there.", "Odo waves."],
                          prepare=lambda s: move_to(s, "player", NEXT_TO_MERCHANT))
    outcome = agent.run_turn('say "hi"')
    line = outcome.event.dialogue[0]
    assert (line.gesture, line.line) == ("waves", "Hello there.")
