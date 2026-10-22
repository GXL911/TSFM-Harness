"""Reader-facing views must use canonical plans and leave evidence unchanged."""

import json
import subprocess
import sys
from copy import deepcopy

import pandas as pd
import pytest

from tsfm_lab.study import prepare_study, run_study, verify_study
from tsfm_lab.study.demo import create_demo
from tsfm_lab.study.inspection import explain_config, inspect_study, render_plan, render_results


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_demo_plan_results_and_read_only_inspection(tmp_path):
    config, output = create_demo(tmp_path / "demo")
    view = explain_config(config)
    assert view["expected_cells"] == 4
    assert view["expected_probe_cells"] == 0
    window = view["cases"][0]["windows"][0]
    assert window["history_rows"] == [8, 20]
    assert window["forecast_rows"] == [20, 24]
    assert "2025-01-01 20:00:00" in window["forecast_timestamps"][0]
    assert "targets=['target']" in render_plan(view)
    prepare_study(config, output)
    summary = run_study(output, record_source=True)
    before = snapshot(output)
    results = inspect_study(output, verify_source=True)
    assert results["verified"] and results["failures"] == []
    assert results["status_counts"] == {"evaluated": 4}
    first = next(
        c for c in results["cells"] if c["origin_index"] == 20 and c["model_key"] == "last"
    )
    assert first["forecast"]["point"] == [[19.0]] * 4
    assert first["forecast"]["truth"] == [[20.0], [21.0], [22.0], [23.0]]
    assert first["forecast"]["quantiles"] == []
    assert "report.json" in results["files"] and "point=" in render_results(results)
    assert snapshot(output) == before
    assert verify_study(output) == summary
    with pytest.raises(ValueError, match="empty"):
        create_demo(tmp_path / "demo")


def test_rejected_requests_are_explained_and_retained(tmp_path, monkeypatch):
    import tsfm_lab.execution.adapter as execution

    config_path, output = create_demo(tmp_path / "demo")
    raw = json.loads(config_path.read_text())
    raw["sources"][0]["calendar"] = ["hour"]
    rich = {
        **deepcopy(raw["cases"][0]),
        "case_id": "rich",
        "future_covariates": ["hour_sin", "hour_cos"],
    }
    raw["cases"].append(rich)
    raw["max_cells"] = 8
    # Preflight must not construct adapters, including expensive imports.
    original = execution.get_forecaster
    monkeypatch.setattr(execution, "get_forecaster", lambda *a, **kw: pytest.fail("loaded model"))
    plan = explain_config(raw, data_root=config_path.parent)
    assert plan["expected_cells"] == 8
    rejected = [m for m in plan["model_matches"] if m["case_id"] == "rich"]
    assert all(m["rejected_cells"] == 2 for m in rejected)
    assert "future covariates" in render_plan(plan)
    prepare_study(raw, output, data_root=config_path.parent)
    monkeypatch.setattr(execution, "get_forecaster", original)
    run_study(output)
    view = inspect_study(output)
    assert view["expected_cells"] == 8
    assert len(view["failures"]) == 4
    assert all(c["forecast"] is None for c in view["cells"] if c["status"] == "execution_failed")
    assert "AdapterCapabilityError" in render_results(view)


def test_explain_frequency_rejection_and_invalid_data(tmp_path):
    path, _ = create_demo(tmp_path / "demo")
    raw = json.loads(path.read_text())
    raw["models"] = [{"model_key": "moirai", "model_name": "moirai2"}]
    raw.pop("comparisons")
    assert "requires adapter configuration" in render_plan(
        explain_config(raw, data_root=path.parent)
    )
    raw["models"][0]["adapter_kwargs"] = {"freq": "15min"}
    assert "incompatible" in render_plan(explain_config(raw, data_root=path.parent))
    frame = pd.read_csv(path.parent / "data.csv")
    frame.loc[1, "date"] = frame.loc[0, "date"]
    frame.to_csv(path.parent / "data.csv", index=False)
    with pytest.raises(ValueError):
        explain_config(raw, data_root=path.parent)


def test_plan_preserves_daily_wall_clock_across_dst(tmp_path):
    path, _ = create_demo(tmp_path / "demo")
    raw = json.loads(path.read_text())
    raw["sources"][0].update(frequency="D", conversion={"timezone": "Europe/Berlin"})
    frame = pd.read_csv(path.parent / "data.csv")
    frame["date"] = pd.date_range("2025-03-11", periods=48, freq="D")
    frame.to_csv(path.parent / "data.csv", index=False)
    window = explain_config(raw, data_root=path.parent)["cases"][0]["windows"][0]
    assert window["history_timestamps"] == [
        "2025-03-19 00:00:00+01:00", "2025-03-30 00:00:00+01:00"
    ]
    assert window["forecast_timestamps"][0] == "2025-03-31 00:00:00+02:00"


def test_cli_demo_explain_inspect_and_tamper_rejection(tmp_path):
    def cli(*args, check=True):
        return subprocess.run(
            [sys.executable, "-m", "tsfm_lab.study.cli", *map(str, args)],
            capture_output=True,
            text=True,
            check=check,
        )

    demo = tmp_path / "demo"
    result = cli("--demo", "--output", demo, "--prepare-only")
    assert "history [8, 20]" in result.stdout
    assert json.loads(result.stdout.splitlines()[-1])["expected_cells"] == 4
    plan = cli("--explain", demo / "config.json", "--format", "json")
    assert json.loads(plan.stdout)["expected_cells"] == 4
    cli("--execute-prepared", demo / "study")
    result = cli("--inspect", demo / "study", "--format", "json")
    assert len(json.loads(result.stdout)["cells"]) == 4
    (demo / "study/report.md").write_text("tampered")
    assert cli("--inspect", demo / "study", check=False).returncode != 0
