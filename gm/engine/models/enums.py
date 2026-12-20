"""Enums shared by world files."""

from enum import StrEnum


class Terrain(StrEnum):
    WALL = "wall"
    FLOOR = "floor"
