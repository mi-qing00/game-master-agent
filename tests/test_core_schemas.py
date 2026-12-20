"""The committed JSON Schemas match the models that define every saved file."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_exported_schemas_match_committed_files():
    """Fails when a model changed but `python scripts/export_schemas.py` was not re-run."""
    spec = importlib.util.spec_from_file_location("export_schemas", ROOT / "scripts" / "export_schemas.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for filename, expected in module.render().items():
        committed = (ROOT / "schemas" / filename).read_text(encoding="utf-8")
        assert committed == expected, f"schemas/{filename} is stale; run scripts/export_schemas.py"
