"""A small social world built in code, for engine tests that must not depend on any shipped story.

Two rooms joined by a doorway. Five people: the player, a watchful guard with a rifle (raises it at anyone
he turns hostile to), a keeper who guards a fact until paid, a cook softened by gifts, and the wolf who lies.
Every engine mechanic the inn uses has a small counterpart here: guarded facts with leak words, lies exposed
by facts, an accusation with supports, a belief rule, event rules, a round-end ending, and the shoot cases.

     x 0123456789A
  y0   ###########
  y1   #...#.H...#     H hearth (7,1)
  y2   #.........#     doorway (4,2) belongs to the front room
  y3   #S..#.....#     S stove (1,3)
  y4   #...#....C#     C cellar door (9,4), locked
  y5   ###########
"""

from __future__ import annotations

import copy
from typing import Any

from gm.engine.models.world import SocialState, SocialWorld
from gm.engine.rules import commands
from gm.engine.rules.minds import change_score
from gm.engine.rules.round import Round
from gm.engine.rules.steps import new_social_state
from tests.social_support import make_round, place

# Places in the test world: beside the keeper, the wolf, the guard and the cook.
BY_KEEPER, BY_WOLF, BY_GUARD, BY_COOK = (7, 4), (6, 2), (9, 2), (3, 2)


def _command(name: str, description: str, params: dict[str, str], requires: list, effects: list, **extra) -> dict:
    return {"name": name, "description": description, "params": params, "requires": requires, "effects": effects,
            **extra}


COMMANDS: dict[str, dict] = {
    "move": _command("move", "Walk to a person, a fixture or a room.", {"to": "place"},
                     [{"op": "not_status", "who": "actor", "name": "detained"}, {"op": "reachable", "to": "$to"}],
                     [{"op": "move", "to": "$to"}], describe="{actor} walks over to {to}"),
    "talk": _command("talk", "Say something to people, or to everyone who can hear you; whisper, talk or shout.",
                     {"to": "audience", "words": "text", "volume": "volume"}, [{"op": "same_area", "who": "$to"}], [{"op": "speak"}],
                     aimed="to", describe="{actor} speaks to {to}", optional=["volume"]),
    "give": _command("give", "Hand an item you hold to someone next to you.", {"item": "item", "target": "character"},
                     [{"op": "holds", "item": "$item"}, {"op": "not_self", "who": "$target"},
                      {"op": "alive", "who": "$target"}, {"op": "adjacent", "who": "$target"}],
                     [{"op": "transfer_item", "item": "$item", "to": "$target"}], aimed="target",
                     describe="{actor} gives the {item} to {target}", reply=True),
    "use": _command("use", "Apply an item you hold to someone next to you.", {"item": "item", "target": "character"},
                    [{"op": "holds", "item": "$item"}, {"op": "alive", "who": "$target"},
                     {"op": "any", "any": [{"op": "is", "who": "$target", "value": "actor"},
                                           {"op": "adjacent", "who": "$target"}]}],
                    [], aimed="target", describe="{actor} holds the {item} out to {target}"),
    "inspect": _command("inspect", "Look closely at a person, a fixture, or an item.", {"target": "inspectable"},
                        [{"op": "can_see", "what": "$target"}], [{"op": "inspect"}], aimed="target",
                        describe="{actor} looks closely at {target}"),
    "detain_rope": _command("detain", "Tie someone down with the rope, with a cooperative helper.",
                            {"target": "character"},
                            [{"op": "holds", "item": "rope"}, {"op": "not_self", "who": "$target"},
                             {"op": "adjacent", "who": "$target"}, {"op": "helper", "attitude": ["cooperative"]}],
                            [{"op": "set_status", "who": "$target", "name": "detained", "rounds": 2},
                             {"op": "set_status", "who": "$target", "name": "held_still", "rounds": 2}],
                            manner="violent", aimed="target", describe="{actor} ties {target} down", reply=True),
    "detain_gunpoint": _command("detain", "Hold someone at gunpoint. Not someone you trust.", {"target": "character"},
                                [{"op": "holds", "item": "rifle"}, {"op": "not_self", "who": "$target"},
                                 {"op": "same_area", "who": "$target"},
                                 {"op": "attitude", "toward": "$target", "not": ["trustful", "cooperative"]}],
                                [{"op": "set_status", "who": "$target", "name": "detained", "rounds": 2},
                                 {"op": "set_status", "who": "actor", "name": "standoff", "target": "$target",
                                  "rounds": 2}],
                                manner="threatening", aimed="target", describe="{actor} levels the rifle at {target}",
                                reply=True),
    "shoot": _command("shoot", "Fire the bullet at someone you have held at gunpoint since last round.",
                      {"target": "character"},
                      [{"op": "holds", "item": "bullet"}, {"op": "holds", "item": "rifle"},
                       {"op": "not_self", "who": "$target"}, {"op": "same_area", "who": "$target"},
                       {"op": "attitude", "toward": "$target", "is": ["hostile"]},
                       {"op": "standoff_ready", "target": "$target"}],
                      [{"op": "consume", "item": "bullet"}, {"op": "count_shot"},
                       {"op": "cases", "cases": [
                           {"when": [{"op": "target_tag", "tag": "werewolf"},
                                     {"op": "status", "who": "target", "name": "exposed"},
                                     {"op": "status", "who": "target", "name": "held_still"}],
                            "then": [{"op": "kill", "who": "target"}, {"op": "end_game", "ending": "good"}]},
                           {"when": [{"op": "target_tag", "tag": "werewolf"},
                                     {"op": "status", "who": "target", "name": "exposed"}],
                            "then": [{"op": "notice", "text": "{target} twists aside."},
                                     {"op": "end_game", "ending": "dodged"}]},
                           {"when": [{"op": "target_tag", "tag": "werewolf"}],
                            "then": [{"op": "kill", "who": "target"}, {"op": "end_game", "ending": "man"}]},
                           {"when": [{"op": "is", "who": "target", "value": "player"}],
                            "then": [{"op": "kill", "who": "target"}, {"op": "end_game", "ending": "ghost"}]},
                           {"when": [], "then": [{"op": "kill", "who": "target"},
                                                 {"op": "end_game", "ending": "wrong"}]}]}],
                      manner="violent", aimed="target", describe="{actor} fires at {target}",
                      heard_afar="A gunshot cracks from the {area}."),
    "unlock": _command("unlock", "Unlock a locked fixture.", {"fixture": "fixture"},
                       [{"op": "at_fixture", "fixture": "$fixture"},
                        {"op": "fixture_state", "fixture": "$fixture", "state": "locked"}],
                       [{"op": "set_fixture_state", "fixture": "$fixture", "state": "unlocked"}],
                       describe="{actor} unlocks the {fixture}"),
}

BASIC = ["move", "talk", "give", "inspect", "use"]


def _card(goal: str) -> dict:
    return {"appearance": "Someone by the fire.", "backstory": "You are snowed in here.", "goal": goal,
            "temperament": "Wary."}


CHARACTERS: dict[str, dict] = {
    "player": {"name": "the hero", "player": True, "pos": [5, 3], "watchful": True, "charisma": 1,
               "knows": ["f_medicine_heals"], "commands": [*BASIC, "detain_rope"]},
    "guard": {"name": "the guard", "pos": [9, 1], "watchful": True, "tags": ["hunter"], "card": _card("Find the wolf."),
              "knows": ["f_shot_arm", "f_fast"], "commands": [*BASIC, "detain_gunpoint", "shoot"],
              "start_scores": {"*": 40}, "guarded": {"f_fast": ["trustful", "cooperative"]},
              # D44: no turn is carried; a rifle raised is a standing reason to act, given by a triggered aim.
              "aims": [{"from_turn": 1, "to_turn": 5, "goal": "Someone in this room has become your enemy.",
                        "when": [{"op": "attitude", "toward": "anyone_here", "is": ["hostile"]}]},
                       {"from_turn": 1, "to_turn": 5, "goal": "You are holding someone at rifle point.",
                        "when": [{"op": "status", "who": "actor", "name": "standoff"}]}],
              "alarming": [{"command": ["detain"]}, {"command": ["talk"], "shout": True}],
              "appraisal": [
                  {"category": "lie_exposed", "detector": "contradiction", "change": 30},
                  {"category": "provocation", "detector": "manner", "change": 30, "manners": ["threatening", "violent"]},
                  {"category": "defends_suspect", "detector": "judgment", "change": 20,
                   "note": "they defend someone you suspect"},
                  {"category": "shares_medicine", "detector": "event", "change": -40,
                   "match": {"command": ["give"], "item": "medicine", "target": "self"}},
                  {"category": "logical_clue", "detector": "clue", "change": -30},
                  {"category": "public_silver_test", "detector": "event", "change": -25,
                   "match": {"command": ["use", "give"], "item_tag": "silver"}}]},
    "keeper": {"name": "the keeper", "pos": [8, 4], "tags": ["fearful"], "card": _card("Get through the night paid."),
               "knows": ["f_bloody_hand"], "commands": [*BASIC, "unlock"],
               "start_scores": {"player": 40, "wolf": 30, "guard": 45, "cook": 15},
               "guarded": {"f_bloody_hand": ["cooperative"]},
               "aims": [{"from_turn": 2, "to_turn": 2, "goal": "Ask the hero to pay.", "prefer_commands": ["talk"]}],
               "appraisal": [
                   {"category": "pays_or_bribes", "detector": "event", "change": -30,
                    "match": {"command": ["give"], "item": "purse", "target": "self"}},
                   {"category": "threatens_inn", "detector": "manner", "change": 30,
                    "manners": ["threatening", "violent"]},
                   {"category": "protects_inn", "detector": "judgment", "change": -20,
                    "note": "they look after the inn"}]},
    "cook": {"name": "the cook", "pos": [2, 2], "card": _card("Feed everyone."),
             "knows": ["f_quiet", "f_cook_blood"], "commands": BASIC, "start_scores": {"*": 25},
             "schedule": [{"turn": 2, "do": {"command": "move", "params": {"to": "hearth"}},
                           "unless": [{"op": "received", "item": "gift"}]}],
             "appraisal": [
                 {"category": "gives_gift", "detector": "event", "change": -30,
                  "match": {"command": ["give"], "item": "gift", "target": "self"}},
                 {"category": "kindness", "detector": "manner", "change": -10, "manners": ["friendly"]},
                 {"category": "cruelty", "detector": "manner", "change": 25, "manners": ["threatening", "violent"]},
                 {"category": "lie_exposed", "detector": "contradiction", "change": 20}]},
    "wolf": {"name": "the wolf", "pos": [6, 1], "tags": ["werewolf"], "charisma": 2, "card": _card("Stay hidden."),
             "knows": ["l_cut", "l_noise", "l_cook_stares"], "commands": BASIC,
             "inspect": "He walks without a limp.", "inspect_reveals": ["f_no_limp"],
             "aims": [{"from_turn": 1, "to_turn": 5, "goal": "Stay hidden and turn suspicion elsewhere.",
                       "prefer_commands": ["talk"]}],
             "start_scores": {"player": 30, "cook": 20, "keeper": 30, "guard": 70},
             "appraisal": [
                 {"category": "detained_me", "detector": "event", "change": 40,
                  "match": {"command": ["detain"], "target": "self"}},
                 {"category": "silver_on_me", "detector": "event", "change": 40,
                  "match": {"command": ["use", "give"], "item_tag": "silver", "target": "self"}}]},
}

FACTS: dict[str, dict] = {
    "f_medicine_heals": {"kind": "fact", "text": "The medicine closes wounds.", "said_with": ["heal", "wound"]},
    "f_bloody_hand": {"kind": "fact", "text": "The wolf's hand was bloody when he came in.",
                      "leak_words": [["hand", "bloody"]]},
    "f_shot_arm": {"kind": "fact", "text": "The guard shot the beast in the arm tonight."},
    "f_fast": {"kind": "fact", "text": "The beast is too quick to hit unless something holds it still.",
               "leak_words": [["too quick", "held still"], ["too fast", "hold"]]},
    "f_quiet": {"kind": "fact", "text": "The back room has been quiet all night.",
                "leak_words": [["back room", "quiet all night"]]},
    "f_cook_blood": {"kind": "fact", "text": "The cook's hands are red from the stew meat."},
    "f_no_limp": {"kind": "fact", "text": "The wolf walks without a limp."},
    "f_flinch": {"kind": "fact", "text": "The wolf recoiled from the silver."},
    "l_cut": {"kind": "lie", "text": "The wolf says he cut his hand chopping wood.",
              "exposed_by": ["f_shot_arm", "f_bloody_hand"]},
    "l_noise": {"kind": "lie", "text": "The wolf says something scratched at the back door.", "exposed_by": ["f_quiet"]},
    "l_cook_stares": {"kind": "lie", "text": "The wolf says the cook stares at the door with bloody hands.",
                      "exposed_by": ["f_cook_blood"]},
    "a_wolf": {"kind": "accusation", "about": "wolf", "text": "The wolf is the werewolf.",
               "supported_by": ["f_bloody_hand", "f_flinch", "f_no_limp"]},
    "a_cook": {"kind": "accusation", "about": "cook", "text": "The cook is the werewolf.",
               "supported_by": ["l_cook_stares"]},
    "a_keeper": {"kind": "accusation", "about": "keeper", "text": "The keeper is the werewolf."},
    "a_guard": {"kind": "accusation", "about": "guard", "text": "The guard is the werewolf."},
    "a_player": {"kind": "accusation", "about": "player", "text": "The hero is the werewolf."},
}

ITEMS: dict[str, dict] = {
    "gift": {"holder": "player", "visible": False, "tags": ["gift"], "description": "A honey cake."},
    "purse": {"holder": "player", "visible": False, "tags": ["money"], "description": "A few coins."},
    "medicine": {"holder": "player", "visible": True, "tags": ["drink"], "description": "A small bottle.",
                 "seen_as": "a small bottle in her bag", "use_hint": "It would heal anyone who drinks it."},
    "silver": {"holder": "cook", "visible": True, "tags": ["silver"], "description": "Silver forks."},
    "rope": {"holder": "keeper", "visible": False, "tags": ["rope"], "description": "A coil of rope."},
    "lantern": {"holder": "stove", "visible": True, "description": "A tin lantern."},
    "rifle": {"holder": "guard", "visible": True, "tags": ["weapon"], "description": "A long rifle."},
    "bullet": {"holder": "guard", "visible": False, "tags": ["silver"], "description": "One silver bullet."},
}

WORLD: dict[str, Any] = {
    "format": "social", "schema_version": 1, "world_id": "rules_world", "world_version": 1,
    "title": "Rules World", "intro": "Snowed in.", "goal": "Find the wolf.",
    "map": ["###########", "#...#.....#", "#.........#", "#...#.....#", "#...#.....#", "###########"],
    "legend": {"#": "wall", ".": "floor"},
    "areas": {"back": {"x": [1, 3], "y": [1, 4], "description": "A small back room."},
              "front": {"x": [4, 9], "y": [1, 4], "description": "The front room, with a hearth."}},
    "rules": {"attitude_bands": [["cooperative", 0], ["trustful", 20], ["suspicious", 40], ["hostile", 100]],
              "persuasion_dc": {"cooperative": 5, "trustful": 10, "suspicious": 15, "hostile": 20},
              "max_turns": 5, "npc_order": ["cook", "keeper", "guard", "wolf"],
              "moods": {"rattled": {"feeling": "You are shaken.", "calmed_by": ["trustful", "cooperative"]}},
              "statuses": {"detained": {"words": "detained (still quick enough to dodge)"},
                           "held_still": {"words": "tied down"}, "exposed": {"hidden": True}}},
    "commands": COMMANDS,
    "characters": CHARACTERS,
    "items": ITEMS,
    "fixtures": {"hearth": {"pos": [7, 1], "name": "the hearth", "description": "A hearth.", "inspect": "Warm."},
                 "stove": {"pos": [1, 3], "name": "the stove", "description": "A stove.",
                           "on_arrive": [{"op": "cases", "cases": [
                               {"when": [{"op": "holds", "item": "lantern", "who": "stove"}],
                                "then": [{"op": "transfer_item", "item": "lantern", "to": "actor"}]}]}]},
                 "cellar": {"pos": [9, 4], "name": "the cellar door", "description": "A cellar door.",
                            "state": "locked"}},
    "facts": FACTS,
    "world_rules": [
        {"id": "clue_chain", "on": "belief", "believes": ["f_bloody_hand", "f_shot_arm"],
         "then": [{"op": "believe", "fact": "a_wolf"}]},
        {"id": "silver_conclusion", "on": "belief", "believes": ["f_flinch"],
         "then": [{"op": "believe", "fact": "a_wolf"}]},
        {"id": "silver_test", "on": "event",
         "match": {"command": ["use", "give"], "item_tag": "silver", "target_tag": "werewolf"},
         "look": "{target} jerks back from the silver as if it burned.",
         "then": [{"op": "reveal", "fact": "f_flinch", "to": "area"},
                  {"op": "set_status", "who": "target", "name": "exposed"},
                  {"op": "cases", "cases": [{"when": [{"op": "holds", "item": "$item", "who": "target"}],
                                             "then": [{"op": "transfer_item", "item": "$item", "to": "actor"}]}]}]},
        {"id": "silver_proof", "on": "event",
         "match": {"command": ["use", "give"], "item_tag": "silver", "target_not_tag": "werewolf"},
         "then": [{"op": "notice", "text": "{target} handles the silver without flinching."}]},
        {"id": "wolf_scares_the_fearful", "on": "belief", "believes": ["a_wolf"],
         "requires": [{"op": "target_tag", "who": "actor", "tag": "fearful"}],
         "look": "{actor} goes pale.", "importance": "normal",
         "then": [{"op": "set_status", "who": "actor", "name": "rattled", "rounds": 2}]},
        {"id": "peak", "on": "round_end",
         "requires": [{"op": "turn_at_least", "turn": 5}, {"op": "alive", "who": "wolf"}],
         "then": [{"op": "end_game", "ending": "peak"}]},
    ],
    "endings": {"good": {"type": "good", "title": "Good", "epilogue": "The wolf is dead."},
                "dodged": {"type": "bad", "title": "Dodged", "epilogue": "The bullet is spent."},
                "man": {"type": "mixed", "title": "A Man", "epilogue": "He dies a man; the shooter is taken."},
                "ghost": {"type": "bad", "title": "Ghost", "epilogue": "The hero is shot."},
                "wrong": {"type": "bad", "title": "Wrong", "epilogue": "The wrong one is shot."},
                "peak": {"type": "bad", "title": "Peak", "epilogue": "The moon peaks."}},
    "clock": ["One.", "Two.", "Three.", "Four.", "Five."],
    "objectives": [{"text": "Find the wolf."},
                   {"knows": ["f_bloody_hand"], "text": "The wolf's hand was bloody. Find out why."},
                   {"knows": ["a_wolf"], "sure": True, "text": "You are sure it is the wolf."}],
}


def rules_world_data() -> dict[str, Any]:
    """A fresh copy of the world's data, to change in a test before validating it."""
    return copy.deepcopy(WORLD)


def rules_world() -> SocialWorld:
    return SocialWorld.model_validate(rules_world_data())


def fresh_rules() -> tuple[SocialWorld, SocialState]:
    world = rules_world()
    return world, new_social_state(world, "test")


def rules_round(number: int = 1, rolls: list[int] | None = None) -> tuple[SocialWorld, SocialState, Round]:
    world, state = fresh_rules()
    return world, state, make_round(world, state, number=number, rolls=rolls)


def guard_with_keeper() -> tuple[SocialWorld, SocialState]:
    """The guard, the keeper and the player within talking distance of each other (D45): whatever the guard says
    at an ordinary voice, the keeper hears, and the guard does not trust the keeper."""
    world, state = fresh_rules()
    state.characters["player"].pos = (8, 2)  # next to the guard (9, 1); the keeper (8, 4) is 3 tiles from him
    return world, state


def rule_named(data, rule_id):
    return next(r for r in data["world_rules"] if r["id"] == rule_id)


def group_round(rolls=None):
    """The player next to the guard, the keeper 2 tiles off: both hear her talk."""
    _, state, rnd = rules_round(rolls=rolls)
    place(state, "player", (8, 2))
    commands.run(rnd, "player", "talk", {"to": ["keeper", "guard"], "words": "Good evening."})
    rnd.queue.clear()
    rnd.records.clear()
    return rnd


def hostile_guard(world, state, target="wolf"):
    """The guard turned against `target` and held them at rifle point on round 1."""
    rnd = make_round(world, state, number=1)
    change_score(rnd, "guard", target, "test", "test", 0, set_at_least=100)
    assert commands.run(rnd, "guard", "detain", {"target": target}).ok
