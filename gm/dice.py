"""Dice with an injected random source, so tests and replays are deterministic.

Every value rolled is recorded. A replay passes the recorded values back in
as `scripted`, which reproduces a past turn exactly without needing a seed.
"""

import random
from collections.abc import Iterable


class DiceExhausted(RuntimeError):
    pass


class Dice:
    def __init__(self, rng: random.Random | None = None, scripted: Iterable[int] | None = None) -> None:
        self._rng = rng or random.Random()
        self._scripted = iter(scripted) if scripted is not None else None
        self._rolled: list[int] = []

    def roll(self, sides: int) -> int:
        if self._scripted is not None:
            try:
                value = next(self._scripted)
            except StopIteration as exc:
                raise DiceExhausted("replay asked for more rolls than were recorded") from exc
            if not 1 <= value <= sides:
                raise ValueError(f"scripted roll {value} is outside 1..{sides}")
        else:
            value = self._rng.randint(1, sides)
        self._rolled.append(value)
        return value

    def take_rolls(self) -> list[int]:
        """Return the rolls made since the last call, and reset."""
        rolled, self._rolled = self._rolled, []
        return rolled
