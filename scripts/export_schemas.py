"""Write JSON Schema files for a world file, state.json and one events.jsonl line.

Run after changing any model in gm/engine/models/, then commit the schemas/ folder.
A test fails if the committed schemas fall out of step with the models.

    python scripts/export_schemas.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gm.engine.models.world import SocialEvent, SocialState, SocialWorld  # noqa: E402

SCHEMAS = {
    "social_world.schema.json": SocialWorld,
    "social_state.schema.json": SocialState,
    "social_event.schema.json": SocialEvent,
}


def render() -> dict[str, str]:
    return {
        filename: json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"
        for filename, model in SCHEMAS.items()
    }


def main() -> None:
    out = ROOT / "schemas"
    out.mkdir(exist_ok=True)
    for filename, text in render().items():
        (out / filename).write_text(text, encoding="utf-8")
        print("wrote", out / filename)


if __name__ == "__main__":
    main()
