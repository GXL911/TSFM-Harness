from __future__ import annotations

import ast
from pathlib import Path


FORBIDDEN_EXECUTION_IMPORT_PREFIXES = (
    "tsfm_lab.benchmark",
    "tsfm_lab.evaluation",
)
FORBIDDEN_GENERIC_PROTOCOL_IMPORT_PREFIXES = (
    "tsfm_lab.domains",
)


def _imported_modules(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.append((node.lineno, node.module))
        elif isinstance(node, ast.Import):
            modules.extend((node.lineno, alias.name) for alias in node.names)
    return modules


def test_execution_package_does_not_import_higher_control_layers():
    execution_root = Path(__file__).resolve().parents[1] / "src" / "tsfm_lab" / "execution"
    violations: list[str] = []

    for path in sorted(execution_root.glob("*.py")):
        for lineno, module in _imported_modules(path):
            if module.startswith(FORBIDDEN_EXECUTION_IMPORT_PREFIXES):
                violations.append(f"{path.name}:{lineno}: {module}")

    assert violations == [], (
        "execution must not depend on higher benchmark/evaluation layers:\n"
        + "\n".join(violations)
    )


def test_generic_protocol_package_does_not_import_domain_semantics():
    protocol_root = Path(__file__).resolve().parents[1] / "src" / "tsfm_lab" / "protocol"
    violations: list[str] = []

    for path in sorted(protocol_root.glob("*.py")):
        for lineno, module in _imported_modules(path):
            if module.startswith(FORBIDDEN_GENERIC_PROTOCOL_IMPORT_PREFIXES):
                violations.append(f"{path.name}:{lineno}: {module}")

    assert violations == [], (
        "generic protocol must remain domain-independent; electricity/market semantics "
        "belong under tsfm_lab.domains and compile into canonical protocol objects:\n"
        + "\n".join(violations)
    )
