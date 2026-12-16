"""The consistency checker catches narration that contradicts the engine's record."""

from gm.tool_engine.checks import check_event
from tests.conftest import NEXT_TO_GOBLIN, move_to
from tests.test_agent import call, done, make_agent


def checks_for(world, tmp_path, replies, player_input, prepare=None, rolls=None):
    agent, _ = make_agent(world, tmp_path, replies, prepare=prepare, rolls=rolls)
    outcome = agent.run_turn(player_input)
    return {f.check for f in check_event(world, outcome.event)}


def unarmed_next_to_goblin(s):
    s.player.inventory = ["sword"]
    s.entities["gate"].open = True
    move_to(s, "player", NEXT_TO_GOBLIN)


def test_flags_a_sword_when_fighting_bare_handed(world, tmp_path):
    found = checks_for(world, tmp_path, [call("attack", target="goblin"), "Your sword flashes."],
                       "attack", prepare=unarmed_next_to_goblin, rolls=[1, 1])
    assert "weapon" in found


def test_flags_a_monster_the_player_has_not_seen(world, tmp_path):
    def never_heard(s):
        s.player.heard_of = {}
    found = checks_for(world, tmp_path, [done(), "Somewhere, a goblin cackles."], "listen", prepare=never_heard)
    assert "unseen entity" in found


def test_flags_copied_engine_labels_and_hp_numbers(world, tmp_path):
    found = checks_for(world, tmp_path, [call("attack", target="goblin"),
                                         "A clean miss! The goblin has 5 hp left."],
                       "attack", prepare=unarmed_next_to_goblin, rolls=[2, 1])
    assert {"engine wording", "hidden numbers"} <= found


def test_clean_narration_passes(world, tmp_path):
    found = checks_for(world, tmp_path, [call("move", to="merchant"), done(), "You weave between the stalls."],
                       "go to the merchant")
    assert found == set()
