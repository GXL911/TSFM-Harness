"""Compilation budgets, explicit conversions and mechanism evidence regressions.

The deterministic pipeline below is only a unit double. Committed real-model
evidence is checked separately without loading the checkpoint.
"""

import json
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab.study import prepare_study, run_study, verify_study
from tsfm_lab.study.artifacts import write_manifest
from tsfm_lab.study.config import compile_config


@pytest.fixture
def config(tmp_path):
    raw = json.loads(
        (Path(__file__).parents[1] / "examples/studies/ett_mechanism_probes_v1.json").read_text()
    )
    frame = pd.DataFrame({"date": pd.date_range("2020-01-01", periods=240, freq="h")})
    for i, name in enumerate(["OT", "HUFL", "HULL", "MUFL", "MULL", "LUFL", "LULL"]):
        frame[name] = np.arange(240, dtype=float) + i
    path = tmp_path / "unit.csv"
    frame.to_csv(path, index=False)
    raw["sources"][0].update(path=path.name, sha256=sha256_bytes(path.read_bytes()))
    raw["cases"][0]["origins"] = [168]
    raw["probes"][0]["origin"] = 168
    return raw


def test_over_budget_is_rejected_before_source_read_or_window_materialization(
    config, tmp_path, monkeypatch
):
    import tsfm_lab.study.config as compiler

    config["cases"][0]["origins"] = [168, 192]
    monkeypatch.setattr(compiler, "load_source", lambda *a: pytest.fail("budget read a source"))
    monkeypatch.setattr(
        compiler, "materialize_window", lambda *a, **kw: pytest.fail("budget materialized a window")
    )
    with pytest.raises(ValueError, match="max_cells budget"):
        compile_config(config, tmp_path)


def test_implicit_panel_budget_is_checked_before_any_window(config, tmp_path, monkeypatch):
    import tsfm_lab.study.config as compiler

    config.pop("probes")
    config["sources"][0].pop("sha256")
    config["sources"][0]["series_id_columns"] = ["id"]
    frame = pd.read_csv(tmp_path / "unit.csv")
    pd.concat([frame.assign(id="001"), frame.assign(id="002")]).to_csv(
        tmp_path / "unit.csv", index=False
    )
    monkeypatch.setattr(
        compiler,
        "materialize_window",
        lambda *a, **kw: pytest.fail("panel budget materialized a window"),
    )
    with pytest.raises(ValueError, match="max_cells budget"):
        compile_config(config, tmp_path)


def test_explicit_conversion_runs_and_replays_without_changing_execution(config, tmp_path):
    times = pd.date_range("2020-01-01", periods=48, freq="h")
    frame = pd.DataFrame(
        {
            "Date": times.strftime("%d/%m/%Y"),
            "Hour": times.hour,
            "ID": "001",
            "Demand": np.arange(48, dtype=float),
            "Température": 5.0,
        }
    )
    path = tmp_path / "converted.csv"
    frame.to_csv(path, index=False, encoding="latin-1")
    source = config["sources"][0]
    source.update(
        path=path.name,
        sha256=sha256_bytes(path.read_bytes()),
        time_column="date",
        series_id_columns=["id"],
        conversion={
            "encoding": "latin-1",
            "timestamp_format": "%d/%m/%Y",
            "hour_column": "Hour",
            "timezone": "Asia/Seoul",
            "rename_columns": {
                "Date": "date",
                "ID": "id",
                "Demand": "target",
                "Température": "temperature",
            },
        },
    )
    config["cases"] = [
        {
            "case_id": "converted",
            "source_id": source["source_id"],
            "target_columns": ["target"],
            "context_length": 12,
            "horizon": 4,
            "origins": [20],
            "quantiles": [],
        }
    ]
    config["models"] = [{"model_key": "last", "model_name": "last_value"}]
    config.pop("probes")
    compiled = compile_config(config, tmp_path)
    request = compiled.requests["converted"][0]
    assert request.series_key == ("001",)
    assert "+09:00" in request.origin.timestamp
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    summary = run_study(output)
    assert summary["status_counts"] == {"evaluated": 1}
    assert verify_study(output) == summary
    altered = deepcopy(config)
    altered["sources"][0]["conversion"]["timezone"] = "UTC"
    assert (
        compile_config(altered, tmp_path).tasks["converted"].dataset.data_revision
        != compiled.tasks["converted"].dataset.data_revision
    )


@pytest.mark.parametrize("change", [{"rename_columns": {"OT": "HUFL"}}, {"hour_column": "OT"}])
def test_invalid_conversion_is_rejected(config, tmp_path, change):
    config["sources"][0]["conversion"] = change
    with pytest.raises(ValueError):
        compile_config(config, tmp_path)


@pytest.fixture
def unit_pipeline(config, monkeypatch):
    from tsfm_lab.adapters.chronos2_direct import Chronos2DirectForecaster
    import tsfm_lab.execution.adapter as session

    revision = config["models"][0]["adapter_kwargs"]["revision"]
    loads = []

    class Pipeline:
        model_context_length = 1024
        quantiles = [0.1, 0.5, 0.9]
        model = SimpleNamespace(config=SimpleNamespace(_commit_hash=revision))

        def predict_quantiles(self, *, inputs, prediction_length, quantile_levels, **kwargs):
            item = inputs[0]
            median = np.repeat(item["target"][:, -1:], prediction_length, axis=1)
            median += next(iter(item["future_covariates"].values()))[None, :]
            q = (
                np.stack([median + level - 0.5 for level in quantile_levels], axis=-1)
                if quantile_levels
                else np.empty((*median.shape, 0), dtype=np.float32)
            )
            return [q], [median]

    def factory(name, **kwargs):
        loads.append(name)
        adapter = Chronos2DirectForecaster(**kwargs)
        adapter._pipeline = Pipeline()
        return adapter

    monkeypatch.setattr(session, "get_forecaster", factory)
    return loads


def test_mechanisms_have_separate_denominator_and_reuse_session(config, tmp_path, unit_pipeline):
    from tsfm_lab.study.bundle import archive_study, verify_bundle

    output = tmp_path / "output"
    frozen = prepare_study(config, output, data_root=tmp_path)
    assert len(frozen["compiled"]["probes"][0]["cases"]) == 7
    summary = run_study(output)
    assert summary["expected_cells"] == 1
    assert summary["status_counts"] == {"evaluated": 1}
    probe = summary["mechanism_probes"][0]
    assert probe["expected_cells"] == 7
    assert probe["checks"]["status"] == "passed"
    assert probe["status_counts"] == {"forecasted": 7}
    assert all(row["cache_hit"] for row in probe["outcomes"])
    assert len(unit_pipeline) == 1
    assert verify_study(output) == summary
    bundle = archive_study(output, tmp_path / "probes.tar.gz")
    assert verify_bundle(bundle)["mechanism_probes"] == [probe]


def test_probe_policy_version_is_frozen_and_legacy_identity_is_preserved(config, tmp_path):
    legacy = compile_config(config, tmp_path).probe_suites[0]
    assert legacy.identity_payload()["schema_version"] == 1
    assert "check_policy" not in legacy.identity_payload()
    config["probes"][0]["check_policy"] = "strict_v1"
    assert (
        compile_config(config, tmp_path).probe_suites[0].identity_payload()
        == legacy.identity_payload()
    )
    config["probes"][0]["check_policy"] = "contract_v2"
    current = compile_config(config, tmp_path).probe_suites[0]
    assert current.fingerprint() != legacy.fingerprint()
    assert current.identity_payload()["schema_version"] == 2
    assert current.identity_payload()["rules"]["future_counterfactual"] == "observe"
    assert [c.request for c in current.cases][0].task_fingerprint == legacy.cases[
        0
    ].request.task_fingerprint
    config["probes"][0]["check_policy"] = "unreviewed"
    with pytest.raises(ValueError, match="check_policy"):
        compile_config(config, tmp_path)


def test_v2_records_absent_sensitivity_and_permutation_difference_but_requires_masks(
    config, tmp_path
):
    from dataclasses import replace
    from tsfm_lab.adapters.baselines import LastValueForecaster
    from tsfm_lab.study.probe_plan import probe_checks

    config["probes"][0]["check_policy"] = "contract_v2"
    suite = compile_config(config, tmp_path).probe_suites[0]
    # Controlled outputs test rule semantics, not any real model capability.
    forecasts = {}
    for case in suite.cases:
        request = case.request
        matrix = np.ones((4, len(request.target_columns)), dtype=np.float32)
        forecasts[case.label] = LastValueForecaster().forecast(
            matrix, list(request.quantiles), request.horizon
        )
    forecasts["target_permuted"].point += 3
    result = probe_checks(suite, forecasts)
    assert result["observations"] == {
        "future_sensitive_at_declared_threshold": False,
        "target_permutation_equivariant_at_declared_tolerance": False,
    }
    with pytest.raises(ValueError, match="did not change"):
        probe_checks(replace(suite, check_policy="strict_v1"), forecasts)
    forecasts["masked_hidden_finite"].point += 1
    with pytest.raises(AssertionError):
        probe_checks(suite, forecasts)


def test_v2_replays_and_rejects_policy_or_observation_tampering(config, tmp_path, unit_pipeline):
    config["probes"][0]["check_policy"] = "contract_v2"
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    summary = run_study(output)
    checks = summary["mechanism_probes"][0]["checks"]
    assert checks["check_policy"] == "contract_v2" and checks["status"] == "passed"
    assert verify_study(output) == summary
    path = output / "probes/information-contract/report.json"
    raw = json.loads(path.read_text())
    raw["checks"]["observations"]["future_sensitive_at_declared_threshold"] = False
    path.write_text(json.dumps(raw))
    write_manifest(output)
    with pytest.raises(ValueError, match="mechanism report"):
        verify_study(output)


def test_failed_mechanisms_keep_all_seven_jobs(config, tmp_path):
    config["models"] = [{"model_key": "chronos2", "model_name": "last_value"}]
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    summary = run_study(output)
    assert summary["status_counts"] == {"execution_failed": 1}
    probe = summary["mechanism_probes"][0]
    assert probe["checks"]["status"] == "not_run"
    assert probe["status_counts"] == {"execution_failed": 7}
    assert len(probe["outcomes"]) == 7
    assert verify_study(output) == summary


def test_probe_transforms_preserve_parent_future_visibility_limits(config, tmp_path):
    parent = compile_config(config, tmp_path).tasks["ETTh1.cyclic_future"]
    rules = parent.to_dict()["availability"]["rules"]
    for rule in rules:
        if rule["kind"] == "known_future":
            rule["max_future_steps"] = parent.horizon
    config["cases"][0]["availability"] = rules
    compiled = compile_config(config, tmp_path)
    for case in compiled.probe_suites[0].cases:
        for name in case.request.future_covariates:
            assert case.task.availability.rule_for(name).max_future_steps == parent.horizon


@pytest.mark.parametrize(
    "field", ["backend_input_sha256", "model_id", "requested_revision", "resolved_revision"]
)
def test_adapter_evidence_rejects_forged_native_identity(config, tmp_path, unit_pipeline, field):
    from tsfm_lab.adapters.evidence import verify_backend_evidence
    from tsfm_lab.core.forecast_artifact import forecast_result_from_artifact_bytes
    from tsfm_lab.runtime.store import FileRunStore

    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    run_study(output)
    row = json.loads(
        (output / "probes/information-contract/cells/original_future.json").read_text()
    )
    store = FileRunStore(output / "probes/information-contract/runtime")
    request = store.load_request("probe-information-contract", row["job_id"])
    forecast = forecast_result_from_artifact_bytes(
        store.read_artifact("probe-information-contract", row["job_id"], name="forecast.json")
    )
    route = compile_config(config, tmp_path).probe_suites[0].route
    verify_backend_evidence(request, route, forecast)
    forecast.metadata[field] = "forged"
    with pytest.raises(ValueError):
        verify_backend_evidence(request, route, forecast)


@pytest.mark.parametrize("corruption", ["plan", "request", "cost", "denominator", "checks"])
def test_probe_replay_rejects_semantic_corruption(config, tmp_path, unit_pipeline, corruption):
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    run_study(output)
    root = output / "probes/information-contract"
    path = root / "cells/original_future.json"
    if corruption == "plan":
        path = root / "plan.json"
        raw = json.loads(path.read_text())
        raw["cases"] = raw["cases"][:-1]
    elif corruption == "checks":
        path = root / "report.json"
        raw = json.loads(path.read_text())
        raw["checks"]["future_counterfactual_max_abs_point_change"] += 1
    else:
        raw = json.loads(path.read_text())
        if corruption == "denominator":
            path.unlink()
        elif corruption == "cost":
            raw["cache_hit"] = False
        else:
            raw["request_fingerprint"] = "0" * 64
    if corruption != "denominator":
        path.write_text(json.dumps(raw))
    write_manifest(output)
    with pytest.raises((ValueError, FileNotFoundError)):
        verify_study(output)


def test_unknown_fev_profile_fails_before_loading(monkeypatch):
    from tsfm_lab.study import fev_compat

    monkeypatch.setattr(fev_compat.metadata, "version", lambda name: "unknown")
    with pytest.raises(ValueError, match="unverified FEV loading profile"):
        fev_compat.load_fev_task(
            SimpleNamespace(load_full_dataset=lambda **kw: pytest.fail("unknown profile loaded"))
        )


@pytest.mark.parametrize("fail", [False, True])
def test_fev_serial_map_is_scoped_and_restored(monkeypatch, fail):
    from tsfm_lab.study import fev_compat

    calls = []

    class Dataset:
        def map(self, **kwargs):
            calls.append(kwargs["num_proc"])

    original = Dataset.map
    monkeypatch.setitem(sys.modules, "datasets", SimpleNamespace(Dataset=Dataset))
    monkeypatch.setattr(fev_compat.metadata, "version", fev_compat.VERIFIED_PROFILE.__getitem__)

    class Task:
        def load_full_dataset(self, *, num_proc):
            assert num_proc == 1
            Dataset().map(num_proc=8)
            if fail:
                raise RuntimeError("load failed")

    if fail:
        with pytest.raises(RuntimeError, match="load failed"):
            fev_compat.load_fev_task(Task())
    else:
        fev_compat.load_fev_task(Task())
    assert calls == [None]
    assert Dataset.map is original
