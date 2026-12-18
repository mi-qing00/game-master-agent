"""The tool registry. The model's prompt lists exactly these tools.

To add an action: write a module with a Tool subclass, add an ActionName
value, and register it here. Nothing else needs to change.
"""

from gm.models import ActionName
from gm.tool_engine.tools.attack import AttackTool
from gm.tool_engine.tools.base import Tool
from gm.tool_engine.tools.interact import InteractTool
from gm.tool_engine.tools.move import MoveTool
from gm.tool_engine.tools.use_item import UseItemTool

TOOLS: dict[str, Tool] = {
    ActionName.MOVE: MoveTool(),
    ActionName.ATTACK: AttackTool(),
    ActionName.USE_ITEM: UseItemTool(),
    ActionName.INTERACT: InteractTool(),
}

__all__ = ["TOOLS", "Tool"]
