"""Tile geometry shared by every world. Movement is four-directional."""

from gm.models.base import Pos


def neighbours(pos: Pos) -> list[Pos]:
    x, y = pos
    return [(x, y - 1), (x, y + 1), (x + 1, y), (x - 1, y)]
