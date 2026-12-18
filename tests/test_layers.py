"""The package boundaries hold: core is shared by both engines and imports neither; the engines never import
each other; models import no engine code except the one documented late import (the world-file check needs
the primitives' argument specs)."""

import ast
from pathlib import Path

import pytest

GM = Path(__file__).resolve().parents[1] / "gm"

# package -> packages it must never import
FORBIDDEN = {
    "gm.core": ("gm.social", "gm.tool_engine"),
    "gm.social": ("gm.tool_engine",),
    "gm.tool_engine": ("gm.social",),
    "gm.models": ("gm.social", "gm.tool_engine"),
}
ALLOWED = {("gm.models.social", "gm.social.primitives")}


def _module(path: Path) -> str:
    parts = path.relative_to(GM.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
    return found


@pytest.mark.parametrize("path", sorted(GM.rglob("*.py")), ids=lambda p: str(p.relative_to(GM)))
def test_module_respects_package_boundaries(path):
    module = _module(path)
    banned = next((b for pkg, b in FORBIDDEN.items() if module == pkg or module.startswith(pkg + ".")), ())
    bad = sorted(
        imp for imp in _imports(path)
        if any(imp == b or imp.startswith(b + ".") for b in banned)
        and not any(module == m and (imp == t or imp.startswith(t + ".")) for m, t in ALLOWED)
    )
    assert not bad, f"{module} imports {bad}"


def test_no_module_left_at_the_top_of_gm():
    """Every module lives in core, models, social or tool_engine."""
    assert sorted(p.name for p in GM.glob("*.py")) == ["__init__.py"]
