"""The study API/CLI must run without checkout scripts or backend locks."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from tsfm_lab.study.provenance import repository_provenance


def test_checkout_provenance_records_available_source_and_lock():
    record = repository_provenance("published-pointer")
    assert record["source_layout"] == "checkout"
    assert record["published_source_commit"] == "published-pointer"
    hashes = record["source_hashes"]
    assert "constraints/chronos2_native_cpu.txt" in hashes
    assert "pyproject.toml" in hashes
    assert "scripts/run_forecast_study.py" in hashes
    assert "src/tsfm_lab/study/replay.py" in hashes


@pytest.mark.parametrize("entry", ["api", "cli"])
def test_installed_layout_executes_replays_and_detects_source_changes(tmp_path, entry):
    package = Path(__file__).resolve().parents[1] / "src/tsfm_lab"
    site = tmp_path / "site-packages"
    shutil.copytree(package, site / "tsfm_lab", ignore=shutil.ignore_patterns("__pycache__"))
    env = {**os.environ, "PYTHONPATH": str(site)}
    data = pd.DataFrame(
        {"date": pd.date_range("2025-01-01", periods=40, freq="h"), "target": range(40)}
    )
    data.to_csv(tmp_path / "data.csv", index=False)
    config = {
        "schema_version": 1,
        "name": "installed-study",
        "max_cells": 2,
        "sources": [
            {"source_id": "data", "path": "data.csv", "time_column": "date", "frequency": "h"}
        ],
        "cases": [
            {
                "case_id": "target",
                "source_id": "data",
                "target_columns": ["target"],
                "context_length": 8,
                "horizon": 4,
                "origins": [12, 24],
                "quantiles": [],
            }
        ],
        "models": [{"model_key": "last", "model_name": "last_value"}],
        "metrics": ["mae", "rmse"],
    }
    (tmp_path / "config.json").write_text(json.dumps(config))
    if entry == "api":
        code = """
import json, sys
from tsfm_lab.study import prepare_study, run_study, verify_study
prepare_study('config.json', 'output')
summary = run_study('output', record_source=True)
assert verify_study('output', verify_source=True) == summary
assert not any(n in sys.modules for n in ('torch', 'chronos', 'transformers', 'fev'))
print(json.dumps({'expected_cells': summary['expected_cells'], 'status_counts': summary['status_counts']}))
"""
        command = [sys.executable, "-c", code]
    else:
        command = [
            sys.executable,
            "-m",
            "tsfm_lab.study.cli",
            "--config",
            "config.json",
            "--output",
            "output",
            "--record-source",
        ]
    result = subprocess.run(
        command, cwd=tmp_path, env=env, check=True, capture_output=True, text=True
    )
    summary = json.loads(result.stdout.splitlines()[-1])
    assert summary["expected_cells"] == 2
    assert summary["status_counts"] == {"evaluated": 2}
    metadata = json.loads((tmp_path / "output/run.json").read_text())["repository"]
    assert metadata["source_layout"] == "installed"
    assert metadata["local_commit"] is None and metadata["dirty"] is None
    assert metadata["source_hashes"]
    assert all(k.startswith("src/tsfm_lab/") for k in metadata["source_hashes"])

    verify = [sys.executable, "-m", "tsfm_lab.study.cli", "--verify", "output", "--verify-source"]
    subprocess.run(verify, cwd=tmp_path, env=env, check=True, capture_output=True, text=True)
    source = site / "tsfm_lab/study/provenance.py"
    with source.open("a") as handle:
        handle.write("\n# changed executing source\n")
    changed = subprocess.run(verify, cwd=tmp_path, env=env, capture_output=True, text=True)
    assert changed.returncode != 0
    assert "current source differs from the recorded executing source" in changed.stderr
    subprocess.run(verify[:-1], cwd=tmp_path, env=env, check=True, capture_output=True, text=True)
