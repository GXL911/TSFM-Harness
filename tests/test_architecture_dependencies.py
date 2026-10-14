from __future__ import annotations

import ast
from pathlib import Path


FORBIDDEN_EXECUTION_IMPORT_PREFIXES = (
    "tsfm_lab.benchmark",
    "tsfm_lab.evaluation",
    "tsfm_lab.study",
)
FORBIDDEN_GENERIC_PROTOCOL_IMPORT_PREFIXES = ("tsfm_lab.domains",)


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
        "execution must not depend on higher benchmark/evaluation layers:\n" + "\n".join(violations)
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


def test_generic_study_does_not_import_data_specific_or_historical_orchestration():
    root = Path(__file__).resolve().parents[1] / "src/tsfm_lab/study"
    violations = [
        f"{path.name}:{line}: {module}"
        for path in root.glob("*.py")
        for line, module in _imported_modules(path)
        if module.startswith(("tsfm_lab.domains", "tsfm_lab.diagnostics"))
    ]
    assert not violations, "\n".join(violations)


def test_markdown_renderer_does_not_own_scoring_or_execution():
    path = Path(__file__).resolve().parents[1] / "src/tsfm_lab/study/report.py"
    forbidden = ("tsfm_lab.evaluation", "tsfm_lab.execution", "tsfm_lab.runtime", "numpy", "pandas")
    assert not [
        (line, module) for line, module in _imported_modules(path) if module.startswith(forbidden)
    ]


def test_generic_replay_has_no_model_specific_branches():
    path = Path(__file__).resolve().parents[1] / "src/tsfm_lab/study/replay.py"
    assert not any(
        module.startswith("tsfm_lab.adapters.chronos") for _, module in _imported_modules(path)
    )
    literals = [
        node.value
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    assert not any("chronos2_direct" in value for value in literals)


def test_legacy_ett_module_has_no_execution_writer():
    path = Path(__file__).resolve().parents[1] / "src/tsfm_lab/diagnostics/chronos2_native_ett.py"
    assert not any(
        module.startswith(("tsfm_lab.execution", "tsfm_lab.study.execution"))
        for _, module in _imported_modules(path)
    )
    names = {n.name for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef)}
    assert not names.intersection(
        {"compile_study", "run_study", "run_probes", "native_backend_manifest"}
    )
