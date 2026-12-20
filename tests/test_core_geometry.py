"""Tile geometry shared by every world."""

from gm.core.geometry import neighbours


def test_a_tile_has_four_neighbours_and_no_diagonals():
    assert sorted(neighbours((2, 2))) == [(1, 2), (2, 1), (2, 3), (3, 2)]
