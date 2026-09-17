from __future__ import annotations

import ast
from pathlib import Path


FORBIDDEN_EXECUTION_IMPORT_PREFIXES = (
    "tsfm_lab.benchmark",
    "tsfm_lab.evaluation",
)


def test_execution_package_does_not_import_higher_control_layers():
    execution_root = Path(__file__).resolve().parents[1] / "src" / "tsfm_lab" / "execution"
    violations: list[str] = []

    for path in sorted(execution_root.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            modules: list[str] = []
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                modules.append(node.module)
            elif isinstance(node, ast.Import):
                modules.extend(alias.name for alias in node.names)

            for module in modules:
                if module.startswith(FORBIDDEN_EXECUTION_IMPORT_PREFIXES):
                    violations.append(f"{path.name}:{node.lineno}: {module}")

    assert violations == [], (
        "execution must not depend on higher benchmark/evaluation layers:\n"
        + "\n".join(violations)
    )
