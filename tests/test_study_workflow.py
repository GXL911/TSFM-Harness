"""Workflow checks use real core stores/scorers and cheap registered adapters."""

from __future__ import annotations

import json
from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab.study import prepare_study, run_study, verify_study
from tsfm_lab.study.config import compile_config


@pytest.fixture
def study_config(tmp_path):
    frame = pd.DataFrame(
        {
            "date": pd.date_range("2025-01-01", periods=50, freq="h"),
            "target": np.arange(50, dtype=float) ** 2,
            "observed": np.arange(50, dtype=float),
        }
    )
    frame.to_csv(tmp_path / "data.csv", index=False)
    base = {
        "source_id": "example",
        "target_columns": ["target"],
        "horizon": 4,
        "context_length": 12,
        "origins": [20, 36],
    }
    return {
        "schema_version": 1,
        "name": "workflow-check",
        "max_cells": 8,
        "sources": [
            {
                "source_id": "example",
                "path": "data.csv",
                "time_column": "date",
                "frequency": "h",
                "calendar": ["hour"],
            }
        ],
        "cases": [
            {**base, "case_id": "target"},
            {**base, "case_id": "point-only", "quantiles": []},
            {
                **base,
                "case_id": "rich",
                "past_covariates": ["observed"],
                "future_covariates": ["hour_sin", "hour_cos"],
            },
        ],
        "models": [
            {"model_key": "last", "model_name": "last_value"},
            {
                "model_key": "seasonal",
                "model_name": "seasonal_naive",
                "adapter_kwargs": {"seasonal_period": 4},
                "cases": ["target"],
            },
        ],
        "metrics": ["mae", "rmse", "mean_weighted_quantile_loss"],
        "optional_metrics": ["mean_weighted_quantile_loss"],
        "step_group_size": 2,
        "comparisons": [
            {
                "name": "baseline",
                "left": {"case_id": "target", "model_key": "last"},
                "right": {"case_id": "target", "model_key": "seasonal"},
                "require_same_history": True,
            },
            {
                "name": "failure-pairs",
                "left": {"case_id": "target", "model_key": "last"},
                "right": {"case_id": "rich", "model_key": "last"},
            },
        ],
    }


def _refresh_manifest(output):
    raw = {
        str(p.relative_to(output)): sha256_bytes(p.read_bytes())
        for p in output.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    }
    (output / "manifest.json").write_text(json.dumps(raw))


def test_freeze_is_model_free_and_fail_closed(study_config, tmp_path, monkeypatch):
    import tsfm_lab.execution.adapter as adapter

    monkeypatch.setattr(
        adapter, "get_forecaster", lambda *a, **kw: pytest.fail("freeze loaded a model")
    )
    frozen = prepare_study(study_config, tmp_path / "output", data_root=tmp_path)
    assert frozen["compiled"]["expected_cells"] == 8
    assert (tmp_path / "output/inputs/example.csv").read_bytes() == (
        tmp_path / "data.csv"
    ).read_bytes()
    assert not (tmp_path / "output/runtime").exists()
    bad = deepcopy(study_config)
    bad["max_cells"] = 7
    with pytest.raises(ValueError, match="budget"):
        compile_config(bad, tmp_path)
    bad = deepcopy(study_config)
    bad["unknown_contract"] = True
    with pytest.raises(ValueError, match="unknown"):
        compile_config(bad, tmp_path)


def test_study_failures_missing_quantiles_pairing_and_session_reuse(study_config, tmp_path):
    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    summary = run_study(output, record_source=True)
    assert summary["status_counts"] == {"evaluated": 6, "execution_failed": 2}
    assert len(summary["failures"]) == 2
    assert len(summary["comparisons"][1]["pairs"]) == 2
    assert summary["comparisons"][1]["differences"][0]["paired_windows"] == 0
    assert summary["costs"][0]["cold_calls"] == 1
    assert summary["costs"][0]["warm_calls"] == 3
    point = next(g for g in summary["groups"] if g["case_id"] == "point-only")
    quantile_metric = point["metrics"][2]
    assert quantile_metric["status_counts"] == {"not_applicable": 2}
    assert quantile_metric["micro"] is None
    assert quantile_metric["expected_windows"] == 2
    target = next(
        g for g in summary["groups"] if g["case_id"] == "target" and g["model_key"] == "last"
    )
    assert target["metrics"][1]["micro"]["value"] != target["metrics"][1]["macro"]["value"]
    assert summary == verify_study(output, verify_source=True)
    with pytest.raises(ValueError, match="already started"):
        run_study(output)


@pytest.mark.parametrize("corruption", ["score", "denominator", "source", "cost", "failure-status"])
def test_replay_rejects_corruption_even_with_rebuilt_manifest(study_config, tmp_path, corruption):
    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    run_study(output)
    cells = [(p, json.loads(p.read_text())) for p in (output / "cells").glob("*.json")]
    if corruption == "source":
        path = output / "inputs/example.csv"
        path.write_bytes(path.read_bytes().replace(b"400.0", b"401.0"))
    else:
        path, raw = next(
            (p, r)
            for p, r in cells
            if r["status"]
            == ("execution_failed" if corruption == "failure-status" else "evaluated")
        )
        if corruption == "denominator":
            path.unlink()
        else:
            if corruption == "score":
                raw["metrics"][0]["value"] += 1
            elif corruption == "cost":
                raw["cache_hit"] = not raw["cache_hit"]
            elif corruption == "failure-status":
                raw["status"] = "score_failed"
            path.write_text(json.dumps(raw))
    _refresh_manifest(output)
    with pytest.raises((ValueError, RuntimeError, FileNotFoundError)):
        verify_study(output)


def test_pairs_require_same_forecast_truth(study_config, tmp_path):
    config = deepcopy(study_config)
    config["cases"][2]["target_columns"] = ["observed"]
    config["cases"][2]["past_covariates"] = []
    with pytest.raises(ValueError, match="identical source, targets"):
        compile_config(config, tmp_path)


def test_same_history_guard_and_lag_contract(study_config, tmp_path):
    config = deepcopy(study_config)
    config["comparisons"][1]["require_same_history"] = True
    with pytest.raises(AssertionError):
        compile_config(config, tmp_path)
    config = deepcopy(study_config)
    config["comparisons"] = []
    config["cases"][0]["availability"] = [
        {"feature": "target", "kind": "target", "publication_lag_steps": 2}
    ]
    compiled = compile_config(config, tmp_path)
    request = compiled.requests["target"][0]
    assert not request.history_available.target.iloc[-2:].any()
    assert request.history.target.iloc[-2:].isna().all()


def test_no_silent_sort_impute_or_duplicate_header(study_config, tmp_path):
    path = tmp_path / "data.csv"
    frame = pd.read_csv(path)
    frame.iloc[::-1].to_csv(path, index=False)
    with pytest.raises(ValueError, match="chronologically"):
        compile_config(study_config, tmp_path)
    frame.to_csv(path, index=False)
    path.write_text(path.read_text().replace("date,target,observed", "date,target,target"))
    with pytest.raises(ValueError, match="unique"):
        compile_config(study_config, tmp_path)


def test_official_fev_task_windows_and_macro_summary(study_config, tmp_path):
    pytest.importorskip("fev")
    from tsfm_lab.study.fev import compare_fev_study

    config = deepcopy(study_config)
    config["models"] = config["models"][:1]
    config["models"][0]["cases"] = ["target", "point-only"]
    config["comparisons"] = []
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    run_study(output)
    differential = compare_fev_study(output)
    assert differential["checked_forecasts"] == 4
    assert differential["max_absolute_difference"] < 1e-10
    assert differential["official_benchmark_population"] is False


def test_scoring_failure_keeps_prediction_cost_and_replays_exception(study_config, tmp_path):
    config = deepcopy(study_config)
    config["models"] = config["models"][:1]
    config["models"][0]["cases"] = ["target"]
    config["comparisons"] = []
    config["metrics"] = ["unknown-metric"]
    config["optional_metrics"] = []
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    summary = run_study(output)
    assert summary["status_counts"] == {"score_failed": 2}
    assert summary["costs"][0]["timed_calls"] == 2
    assert list(summary["run_statuses"].values()) == ["completed"]
    assert verify_study(output) == summary


def test_panel_series_are_separate_requests_and_keep_csv_id_spelling(study_config, tmp_path):
    config = deepcopy(study_config)
    config["models"] = config["models"][:1]
    config["models"][0]["cases"] = ["target"]
    config["comparisons"] = []
    config["sources"][0]["series_id_columns"] = ["id"]
    first = pd.read_csv(tmp_path / "data.csv")
    second = first.copy()
    first["id"], second["id"] = "001", "002"
    second["target"] += 1000
    pd.concat([first, second]).to_csv(tmp_path / "data.csv", index=False)
    compiled = compile_config(config, tmp_path)
    assert {r.series_key for r in compiled.requests["target"]} == {("001",), ("002",)}
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    summary = run_study(output)
    assert summary["expected_cells"] == 4
    assert summary["costs"][0]["cold_calls"] == 1
    assert verify_study(output) == summary


def test_portable_bundle_replays_without_original_csv(study_config, tmp_path):
    from tsfm_lab.study.bundle import archive_study, verify_bundle

    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    run_study(output, record_source=True)
    bundle = archive_study(output, tmp_path / "study.tar.gz")
    import tarfile

    with tarfile.open(bundle, "r:gz") as archive:
        names = archive.getnames()
        assert "runtime/study-last/events/000000000001.json" in names
        assert all("\\" not in name for name in names)
    (tmp_path / "data.csv").unlink()
    result = verify_bundle(bundle, verify_source=True)
    assert result["expected_cells"] == 8
    assert result["status_counts"]["execution_failed"] == 2
