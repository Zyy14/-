from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def test_production_demo_imports_stay_inside_adapter_and_ai_facade():
    production_files = [ROOT / "app.py", *(ROOT / "core").rglob("*.py")]
    importers = {
        path.relative_to(ROOT).as_posix()
        for path in production_files
        if any(name.startswith("demo.collage_poster") for name in _imports(path))
    }

    assert importers == {"core/collage_adapter.py", "core/collage_ai_facade.py"}


def test_demo_does_not_depend_on_production_collage_integration_modules():
    forbidden = {"core.collage_adapter", "core.collage_ai_facade", "core.collage_result_store"}
    offenders = {
        path.relative_to(ROOT).as_posix(): sorted(_imports(path) & forbidden)
        for path in (ROOT / "demo" / "collage_poster").rglob("*.py")
        if _imports(path) & forbidden
    }

    assert offenders == {}
