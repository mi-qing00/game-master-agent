"""The contract every tool follows.

validate: is the argument well formed?           (shape only, no state)
check:    is the action legal right now?          (reads state, never writes)
apply:    carry it out.                           (writes state; only called after check passed)

Keeping `check` read-only is what makes "an illegal action leaves the state
unchanged" true by construction rather than by careful coding in every tool.
"""

from typing import Any, ClassVar

from pydantic import BaseModel, ValidationError

from gm.core.dice import Dice
from gm.models import GameState, Result, World


class Tool:
    name: ClassVar[str]
    Args: ClassVar[type[BaseModel]]
    guide: ClassVar[str]
    """One-line description, inserted into the planner's prompt."""
    use_when: ClassVar[str] = ""
    avoid_when: ClassVar[str] = ""
    examples: ClassVar[list[tuple[dict[str, Any], str]]] = []

    def validate(self, argument: dict[str, Any]) -> tuple[BaseModel | None, str]:
        try:
            return self.Args.model_validate(argument), ""
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or 'argument'}: {err['msg']}" for err in exc.errors()
            )
            return None, problems

    def check(self, world: World, state: GameState, actor: str, args: Any) -> Result:
        raise NotImplementedError

    def apply(self, world: World, state: GameState, actor: str, args: Any, dice: Dice) -> Result:
        raise NotImplementedError
