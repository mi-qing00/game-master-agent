"""The tool registry. The model's prompt lists exactly these tools.

To add an action: write a module with a Tool subclass, add an ActionName
value, and register it here. Nothing else needs to change.
"""

from gm.models import ActionName
from gm.tools.attack import AttackTool
from gm.tools.base import Tool
from gm.tools.interact import InteractTool
from gm.tools.move import MoveTool
from gm.tools.use_item import UseItemTool

TOOLS: dict[str, Tool] = {
    ActionName.MOVE: MoveTool(),
    ActionName.ATTACK: AttackTool(),
    ActionName.USE_ITEM: UseItemTool(),
    ActionName.INTERACT: InteractTool(),
}

__all__ = ["TOOLS", "Tool"]
