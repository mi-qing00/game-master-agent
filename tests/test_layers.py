"""The package boundaries hold (D63). Dependencies point inward:

    frontends  ->  engine  ->  agents  ->  core
    inside the engine:  session, evals  ->  prompts  ->  rules  ->  models
    inside the rules:   minds  ->  round  (minds never import speech, hearing, witness, handover or scheduling)

core knows no game and no model; agents know models (the language kind) but no game; the engine never knows how
its output is shown; a rule never builds a prompt or touches a file. One documented late import is allowed: the
world-file check needs the primitives' argument specs.
"""

import ast
from pathlib import Path

import pytest

GM = Path(__file__).resolve().parents[1] / "gm"

# package -> packages it must never import
FORBIDDEN = {
    "gm.core": ("gm.agents", "gm.engine", "gm.frontends"),
    "gm.agents": ("gm.engine", "gm.frontends"),
    "gm.engine": ("gm.frontends",),
    "gm.engine.models": ("gm.agents", "gm.engine.rules", "gm.engine.prompts", "gm.engine.session", "gm.engine.evals",
                         "gm.frontends"),
    "gm.engine.rules": ("gm.agents", "gm.engine.prompts", "gm.engine.session", "gm.engine.evals", "gm.frontends"),
    # The first edge of the mechanics split (M2): minds react to what happened, never to how it was said or heard.
    "gm.engine.rules.minds": ("gm.agents", "gm.engine.prompts", "gm.engine.session", "gm.engine.evals", "gm.frontends",
                              "gm.engine.rules.speech", "gm.engine.rules.hearing", "gm.engine.rules.witness",
                              "gm.engine.rules.handover", "gm.engine.rules.scheduler", "gm.engine.rules.steps"),
    "gm.engine.rules.round": ("gm.agents", "gm.engine.prompts", "gm.engine.session", "gm.engine.evals", "gm.frontends",
                              "gm.engine.rules.minds"),
    "gm.engine.prompts": ("gm.engine.session", "gm.engine.evals", "gm.frontends"),
    "gm.engine.session": ("gm.engine.evals", "gm.frontends"),
}
ALLOWED = {("gm.engine.models.world", "gm.engine.rules.primitives")}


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
    owners = sorted((pkg for pkg in FORBIDDEN if module == pkg or module.startswith(pkg + ".")), key=len, reverse=True)
    banned = FORBIDDEN[owners[0]] if owners else ()
    bad = sorted(
        imp for imp in _imports(path)
        if any(imp == b or imp.startswith(b + ".") for b in banned)
        and not any(module == m and (imp == t or imp.startswith(t + ".")) for m, t in ALLOWED)
    )
    assert not bad, f"{module} imports {bad}"


def test_no_module_left_at_the_top_of_gm():
    """Every module lives in a package: core, agents, engine or frontends."""
    assert sorted(p.name for p in GM.glob("*.py")) == ["__init__.py"]
