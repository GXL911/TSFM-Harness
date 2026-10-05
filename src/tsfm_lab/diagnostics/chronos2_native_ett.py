"""Historical v1 ETT workflow, retained for its archived format and probes.

New experiment orchestration belongs in ``tsfm_lab.study``.

This is an information-set ablation, not an official ETT/FEV benchmark or a
claim that ETTh1 was absent from checkpoint pretraining.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import time
from collections import defaultdict
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import canonical_json, sha256_bytes
from tsfm_lab.adapters.chronos2_direct import (
    Chronos2DirectForecaster,
    chronos2_payload_document,
    chronos2_request_payload,
)
from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
    _cell_identity_payload,
)
from tsfm_lab.benchmark.dispatch import execute_plan_cell
from tsfm_lab.benchmark.governance import (
    AcceptancePolicy,
    CellObservation,
    evaluate_acceptance,
    resolve_experiment_evidence,
)
from tsfm_lab.benchmark.store import FileBenchmarkStore
from tsfm_lab.core.forecast_artifact import (
    forecast_result_artifact_bytes,
    forecast_result_from_artifact_bytes,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.aggregation import aggregate_metric_records
from tsfm_lab.evaluation.contracts import (
    EvaluationRequest,
    EvaluationTarget,
    build_evaluation_request,
)
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.evidence import build_evaluation_evidence
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.evaluation.store import FileEvaluationStore
from tsfm_lab.execution.coordinator import ExecutionCoordinator
from tsfm_lab.execution.providers import InProcessProvider
from tsfm_lab.protocol.plan import ForecastRequestPlan
from tsfm_lab.protocol.request import build_forecast_request
from tsfm_lab.protocol.window import materialize_window
from tsfm_lab.runtime.codec import (
    canonical_request_json,
    forecast_request_fingerprint,
    forecast_request_from_dict,
)
from tsfm_lab.runtime.job import ForecastJob, ModelRoute
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.availability import InformationAvailabilityContract
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec
from tsfm_lab.verification.backend_smoke import validate_evidence_manifest

MODEL_ID = "amazon/chronos-2"
MODEL_REVISION = "29ec3766d36d6f73f0696f85560a422f50e8498c"
MODEL_WEIGHTS_SHA256 = "ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42"
DATA_REVISION = "1d16c8f4f943005d613b5bc962e9eeb06058cf07"
DATA_SHA256 = "f18de3ad269cef59bb07b5438d79bb3042d3be49bdeecf01c1cd6d29695ee066"
DATA_URL = (
    f"https://raw.githubusercontent.com/zhouhaoyi/ETDataset/{DATA_REVISION}/ETT-small/ETTh1.csv"
)
DEFAULT_ORIGINS = (12000, 12600, 13200, 13800, 14400, 15000, 15600, 16200)
MEASUREMENTS = ("HUFL", "HULL", "MUFL", "MULL", "LUFL", "LULL")
CALENDAR = ("hour_sin", "hour_cos", "weekday_sin", "weekday_cos")
ARMS = {
    "target_only": ((), ()),
    "past_measurements": (MEASUREMENTS, ()),
    "calendar_history_only": (MEASUREMENTS + CALENDAR, ()),
    "calendar_future_known": (MEASUREMENTS, CALENDAR),
}
PLAN = EvaluationPlan(
    tuple(
        MetricSpec.from_dict(name)
        for name in (
            "mae",
            "rmse",
            "mean_pinball_loss",
            "mean_weighted_quantile_loss",
        )
    ),
    plan_name="native-ett-median-and-quantiles-v1",
)


def _json(raw):
    return canonical_json(raw)


def _sha(data):
    return sha256_bytes(data)


def _file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_environment_profile():
    if sys.version_info[:2] != (3, 12):
        raise ValueError("the recorded clean CPU profile requires Python 3.12.")
    path = Path(__file__).resolve().parents[3] / "constraints/chronos2_native_cpu.txt"
    for line in path.read_text().splitlines():
        if line and not line.startswith(("#", "--")):
            package, version = line.split("==")
            if metadata.version(package) != version:
                raise ValueError(f"clean CPU profile mismatch for {package}.")


def _source_hashes():
    root = Path(__file__).resolve().parents[3]
    files = list((root / "src/tsfm_lab").rglob("*.py"))
    files += [root / "constraints/chronos2_native_cpu.txt", root / "pyproject.toml"]
    return {str(path.relative_to(root)): _sha(path.read_bytes()) for path in sorted(files)}


def compile_study(dataset_path: Path, origins=DEFAULT_ORIGINS):
    """Use core role/availability materialization; never hand-build future truth."""
    data = dataset_path.read_bytes()
    if _sha(data) != DATA_SHA256:
        raise ValueError("ETTh1 snapshot digest differs from the pinned source.")
    if not origins or len(set(origins)) != len(origins):
        raise ValueError("origins must be non-empty and unique.")
    frame = pd.read_csv(dataset_path)
    frame["date"] = pd.to_datetime(frame["date"])
    if not frame.date.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all():
        raise ValueError("ETTh1 must have a unique, continuous hourly time grid.")
    hour, weekday = frame.date.dt.hour, frame.date.dt.dayofweek
    for name, value in zip(
        CALENDAR,
        (
            np.sin(2 * np.pi * hour / 24),
            np.cos(2 * np.pi * hour / 24),
            np.sin(2 * np.pi * weekday / 7),
            np.cos(2 * np.pi * weekday / 7),
        ),
    ):
        frame[name] = value
    cases, targets, requests = [], {}, {}
    for arm, (past, future) in ARMS.items():
        spec = DatasetSpec(
            "ETTh1-native-information-study",
            ("OT",),
            past_covariates=past,
            future_covariates=future,
            time_column="date",
            frequency="h",
            data_revision=DATA_SHA256,
        )
        dataset = ForecastDataset(spec, frame)
        task = ForecastTaskSpec(f"etth1-{arm}", spec, horizon=24, context_length=168)
        compiled = []
        for index in origins:
            window = materialize_window(
                dataset, task, ForecastOrigin(index, origin_id=f"ett-{index}")
            )
            request = build_forecast_request(window, task)
            compiled.append(request)
            targets[(arm, index)] = EvaluationTarget.from_window(window)
            requests[(arm, index)] = request
        request_plan = ForecastRequestPlan.from_requests(
            protocol_payload={
                "kind": "fixed_hourly_information_ablation",
                "origins": list(origins),
                "context_length": 168,
                "horizon": 24,
                "overlap": "none",
            },
            requests=tuple(compiled),
        )
        cases.append(
            BenchmarkCaseSpec.from_request_plan(
                case_id=arm,
                request_plan=request_plan,
                evaluation_plan=PLAN,
            )
        )
    for index in origins:
        a = requests[("calendar_history_only", index)]
        b = requests[("calendar_future_known", index)]
        pd.testing.assert_frame_equal(a.history, b.history)
        pd.testing.assert_frame_equal(a.history_available, b.history_available)
        np.testing.assert_array_equal(
            targets[("calendar_history_only", index)].values,
            targets[("calendar_future_known", index)].values,
        )
    return tuple(cases), targets, requests


def _artifact_record(request, forecast):
    raw = forecast_result_artifact_bytes(forecast)
    record = {
        "request_json": canonical_request_json(request),
        "request_fingerprint": forecast_request_fingerprint(request),
        "forecast_artifact_json": raw.decode(),
        "forecast_artifact_sha256": _sha(raw),
    }
    if forecast.model_name == "chronos2_direct":
        doc = chronos2_payload_document(chronos2_request_payload(request), request)
        record["backend_input_json"] = _json(doc)
        if _sha(record["backend_input_json"].encode()) != forecast.metadata["backend_input_sha256"]:
            raise ValueError("persisted backend input does not match actual forecast metadata.")
    return record


def _official_scores(target, forecast, history):
    from fev.metrics import MAE, RMSE, WQL

    def batch(array):
        return (array if array.ndim == 3 else array[None, ...]).astype(np.float64)

    q_pred = (
        forecast.quantiles.transpose(0, 2, 3, 1)
        if forecast.quantiles.ndim == 4
        else forecast.quantiles.transpose(1, 2, 0)[None, ...]
    )
    past = batch(history)
    kwargs = dict(
        y_true=batch(target),
        y_pred=batch(forecast.point),
        y_past=past,
        y_past_lengths=np.full(past.shape[0], past.shape[1]),
        q_pred=q_pred.astype(np.float64),
        seasonality=24,
        quantile_levels=forecast.quantile_levels,
    )
    return {
        "mae": MAE().compute(**kwargs),
        "rmse": RMSE().compute(**kwargs),
        "mean_weighted_quantile_loss": WQL().compute(**kwargs),
    }


def _task_for_request(request, task_id, dataset_id, *, lag=0, revision=DATA_SHA256):
    spec = DatasetSpec(
        dataset_id,
        request.target_columns,
        past_covariates=request.past_covariates,
        future_covariates=request.future_covariates,
        time_column="date",
        frequency="h",
        data_revision=revision,
    )
    availability = spec.default_availability_contract()
    if lag:
        availability = InformationAvailabilityContract(
            tuple(
                replace(rule, publication_lag_steps=lag) if rule.feature == "HUFL" else rule
                for rule in availability.rules
            )
        )
    return ForecastTaskSpec(
        task_id,
        spec,
        horizon=request.horizon,
        quantiles=request.quantiles,
        context_length=len(request.history),
        availability=availability,
    )


def run_probes(requests, model):
    """Real checkpoint probes, separate from the eight lawful scored windows."""
    base = deepcopy(requests[("calendar_future_known", next(iter(DEFAULT_ORIGINS)))])
    records = []

    def predict(label, request):
        kind = (
            "mask_visibility"
            if label.startswith("masked_")
            else "target_permutation"
            if label.startswith("joint_")
            else label
        )
        revision = DATA_SHA256
        if label.startswith("counterfactual_"):
            revision = "counterfactual:" + _sha(
                _json(
                    chronos2_payload_document(chronos2_request_payload(request), request)
                ).encode()
            )
        task = _task_for_request(
            request,
            f"etth1-probe-{kind}",
            "ETTh1-mechanism-probes",
            lag=24 if kind == "mask_visibility" else 0,
            revision=revision,
        )
        request.task_fingerprint = task.fingerprint()
        result = model.forecast_request(request)
        records.append(
            {"label": label, "task_spec": task.to_dict(), **_artifact_record(request, result)}
        )
        return result

    original = predict("original_future", base)
    changed = deepcopy(base)
    changed.future_known.iloc[:, :] = np.roll(changed.future_known.to_numpy(), 12, axis=0)
    perturbed = predict("counterfactual_future_probe_only", changed)
    future_delta = float(np.max(np.abs(original.point - perturbed.point)))
    if future_delta <= 1e-6:
        raise ValueError("counterfactual future inputs did not change real predictions.")
    masked = deepcopy(base)
    masked.history_available.loc[masked.history.index[-24:], "HUFL"] = False
    masked.history.loc[masked.history.index[-24:], "HUFL"] = np.nan
    masked_result = predict("masked_nan", masked)
    hidden = deepcopy(masked)
    hidden.history.loc[hidden.history.index[-24:], "HUFL"] = 1e9
    hidden_result = predict("masked_hidden_finite", hidden)
    np.testing.assert_array_equal(masked_result.point, hidden_result.point)
    np.testing.assert_array_equal(masked_result.quantiles, hidden_result.quantiles)
    assert (
        masked_result.metadata["backend_input_sha256"]
        == hidden_result.metadata["backend_input_sha256"]
    )
    point_only = predict("point_only", replace(base, quantiles=()))
    assert point_only.quantiles.shape == (0, 24, 1)
    joint = deepcopy(base)
    joint.target_columns = ("OT", "HUFL")
    joint.past_covariates = tuple(name for name in base.past_covariates if name != "HUFL")
    joint.history = joint.history[
        list(joint.target_columns + joint.past_covariates + joint.future_covariates)
    ]
    joint.history_available = joint.history_available[joint.history.columns]
    joint.__post_init__()
    first = predict("joint_OT_HUFL", joint)
    reordered = deepcopy(joint)
    reordered.target_columns = tuple(reversed(joint.target_columns))
    columns = list(
        reordered.target_columns + reordered.past_covariates + reordered.future_covariates
    )
    reordered.history = reordered.history[columns]
    reordered.history_available = reordered.history_available[columns]
    second = predict("joint_HUFL_OT", reordered)
    np.testing.assert_allclose(first.point, second.point[:, ::-1], rtol=1e-5, atol=1e-5)
    np.testing.assert_allclose(first.quantiles, second.quantiles[:, :, ::-1], rtol=1e-5, atol=1e-5)
    return {
        "records": records,
        "future_counterfactual_max_abs_point_change": future_delta,
        "mask_hidden_values_invariant": True,
        "point_only_passed": True,
        "joint_target_permutation_max_abs_difference": float(
            np.max(np.abs(first.point - second.point[:, ::-1]))
        ),
    }


def _summarize(records):
    groups = defaultdict(list)
    for row in records:
        if row["status"] == "evaluated":
            groups[row["arm"]].append(row)
    result = {}
    for arm, rows in groups.items():
        # Aggregate the same canonical metric records, preserving task/route identity.
        from tsfm_lab.evaluation.records import MetricRecord

        metrics = tuple(MetricRecord.from_dict(raw) for row in rows for raw in row["metrics"])
        values = {item.metric_name: item.value for item in aggregate_metric_records(metrics)}
        result[arm] = {
            "windows": len(rows),
            "values": values,
            "elapsed_seconds": sum(row["elapsed_seconds"] for row in rows),
            "point_kind": rows[0]["point_kind"],
            "warm_median_seconds": float(
                np.median([row["elapsed_seconds"] for row in rows if row["cache_hit"]])
            ),
            "cold_windows": sum(not row["cache_hit"] for row in rows),
        }
    paired = []
    for left, right in (
        ("target_only", "past_measurements"),
        ("past_measurements", "calendar_history_only"),
        ("calendar_history_only", "calendar_future_known"),
    ):
        a = {row["origin_index"]: row for row in groups[left]}
        b = {row["origin_index"]: row for row in groups[right]}
        deltas = []
        for origin in sorted(a.keys() & b.keys()):
            ma = next(raw["value"] for raw in a[origin]["metrics"] if raw["metric_name"] == "mae")
            mb = next(raw["value"] for raw in b[origin]["metrics"] if raw["metric_name"] == "mae")
            deltas.append({"origin_index": origin, "mae_difference_right_minus_left": mb - ma})
        paired.append(
            {
                "left": left,
                "right": right,
                "paired_windows": len(deltas),
                "right_better_windows": sum(
                    row["mae_difference_right_minus_left"] < 0 for row in deltas
                ),
                "differences": deltas,
            }
        )
    return {"arms": result, "paired_mae": paired}


def run_study(
    dataset_path: Path, output: Path, *, threads=2, clean_environment=False, source_commit=None
):
    import torch

    if clean_environment:
        _check_environment_profile()

    if output.exists() and any(output.iterdir()):
        raise FileExistsError("output directory must be empty; existing evidence is immutable.")
    output.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(threads)
    torch.manual_seed(0)
    started = time.perf_counter()
    cases, targets, requests = compile_study(dataset_path)
    tasks = {}
    for arm in ARMS:
        request = requests[(arm, DEFAULT_ORIGINS[0])]
        task = _task_for_request(request, f"etth1-{arm}", "ETTh1-native-information-study")
        if task.fingerprint() != request.task_fingerprint:
            raise ValueError("compiled task contract does not match study request.")
        tasks[task.fingerprint()] = task.to_dict()
    route = ModelRoute.from_dict(
        "chronos2_direct",
        model_id=MODEL_ID,
        adapter_kwargs={"revision": MODEL_REVISION, "device_map": "cpu"},
    )
    studies = (
        ExperimentSpec(
            BenchmarkSpec("native-etth1-ablation", "1", cases),
            (SystemUnderTestSpec("chronos2", route),),
        ),
        ExperimentSpec(
            BenchmarkSpec("native-etth1-baselines", "1", (cases[0],)),
            (
                SystemUnderTestSpec("last_value", ModelRoute.from_dict("last_value")),
                SystemUnderTestSpec(
                    "seasonal_naive",
                    ModelRoute.from_dict("seasonal_naive", adapter_kwargs={"seasonal_period": 24}),
                ),
            ),
        ),
    )
    benchmark_store = FileBenchmarkStore(output / "benchmark")
    run_store = FileRunStore(output / "runtime")
    eval_store = FileEvaluationStore(output / "evaluation")
    records, experiments = [], []
    provider = InProcessProvider()
    coordinator = ExecutionCoordinator(run_store, provider)
    try:
        for index, experiment in enumerate(studies):
            plan = materialize_experiment_plan(experiment, {})
            benchmark_store.persist_benchmark(experiment.benchmark)
            benchmark_store.persist_experiment(experiment)
            benchmark_store.persist_plan(plan)
            run_id = f"chronos2-native-etth1-{index}"
            run_store.start_run(run_id)
            observations = {}
            for cell in plan.cells:
                arm = cell.benchmark_case_id if index == 0 else cell.sut_id
                row = {
                    "arm": arm,
                    "origin_index": cell.request.origin.target_start_index,
                    "run_id": run_id,
                    "job_id": cell.expected_job_id,
                    "cell_id": cell.cell_id,
                    "model_route": next(
                        s.model_route.to_dict() for s in experiment.suts if s.sut_id == cell.sut_id
                    ),
                }
                try:
                    result = execute_plan_cell(
                        plan, cell.cell_id, run_id=run_id, coordinator=coordinator
                    )
                    target = targets[
                        (cell.benchmark_case_id, cell.request.origin.target_start_index)
                    ]
                    eval_store.persist_target(run_id, cell.expected_job_id, target)
                    evaluation = build_evaluation_request(
                        run_store, run_id, cell.expected_job_id, target
                    )
                    metrics = evaluate_request(evaluation, PLAN)
                    evidence = build_evaluation_evidence(run_id, PLAN, metrics)
                    eval_store.persist_evidence(evidence)
                    forecast = result.forecast
                    row.update(_artifact_record(cell.request, forecast))
                    row.update(
                        status="evaluated",
                        target=target.to_dict(),
                        target_fingerprint=target.fingerprint(),
                        metrics=[m.to_dict() for m in metrics],
                        evaluation_evidence_id=evidence.evidence_id,
                        runtime_policy_fingerprint=evaluation.runtime_policy_fingerprint,
                        model_route_fingerprint=evaluation.model_route_fingerprint,
                        task_fingerprint=evaluation.task_fingerprint,
                        point_kind=forecast.point_kind.value,
                        elapsed_seconds=result.elapsed_seconds,
                        cache_hit=json.loads(result.metadata_json)["adapter_session"]["cache_hit"],
                    )
                    observations[cell.cell_id] = CellObservation(
                        run_id,
                        cell.expected_job_id,
                        run_store.load_state(run_id).jobs[cell.expected_job_id].status,
                        evidence,
                    )
                except Exception as exc:
                    row.update(status="failed", error_type=type(exc).__name__, error=str(exc))
                    state = run_store.load_state(run_id).jobs.get(cell.expected_job_id)
                    if state is not None:
                        observations[cell.cell_id] = CellObservation(
                            run_id, cell.expected_job_id, state.status
                        )
                records.append(row)
                print(f"{arm} origin={row['origin_index']} {row['status']}", flush=True)
            state = run_store.load_state(run_id)
            if len(state.committed_job_ids) == len(plan.cells):
                run_store.complete_run(run_id)
            evidence = resolve_experiment_evidence(plan, observations)
            benchmark_store.persist_evidence(evidence)
            policy = AcceptancePolicy(policy_name="native-ett-all-cells-and-metrics")
            acceptance = evaluate_acceptance(plan, evidence, policy)
            benchmark_store.persist_acceptance_policy(policy)
            benchmark_store.persist_acceptance(acceptance)
            experiments.append(
                {
                    "plan_fingerprint": plan.plan_fingerprint,
                    "plan": plan.identity_payload(),
                    "expected_cells": len(plan.cells),
                    "acceptance": acceptance.identity_payload(),
                }
            )
    finally:
        provider.close()
    model = Chronos2DirectForecaster(revision=MODEL_REVISION)
    try:
        try:
            probes = run_probes(requests, model)
        except Exception as exc:
            probes = {"records": [], "error_type": type(exc).__name__, "error": str(exc)}
    finally:
        model.unload()
    packages = {
        name: metadata.version(name)
        for name in (
            "torch",
            "chronos-forecasting",
            "transformers",
            "huggingface-hub",
            "fev",
            "datasets",
            "numpy",
            "pandas",
        )
    }
    result = {
        "schema_version": 1,
        "study_kind": "real_checkpoint_information_ablation",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {"url": DATA_URL, "revision": DATA_REVISION, "sha256": DATA_SHA256},
        "checkpoint": {
            "model_id": MODEL_ID,
            "revision": MODEL_REVISION,
            "weights_sha256": MODEL_WEIGHTS_SHA256,
        },
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "packages": packages,
            "threads": threads,
            "device": "cpu",
            "dtype": "float32",
            "clean_environment_attested": clean_environment,
        },
        "repository": {
            "published_source_commit": source_commit,
            "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "dirty": bool(
                subprocess.check_output(["git", "status", "--porcelain"], text=True).strip()
            ),
            "upstream_base_commit": "b6771acc3608ce6a2ecb5098b15132688eb1bdc6",
            "source_hashes": _source_hashes(),
        },
        "evaluation_plan": PLAN.identity_payload(),
        "task_specs": tasks,
        "experiments": experiments,
        "expected_jobs": sum(e["expected_cells"] for e in experiments),
        "records": records,
        "probes": probes,
        "summary": _summarize(records),
        "elapsed_seconds": time.perf_counter() - started,
        "limitations": [
            "Eight predeclared hourly windows; no tuning or statistical significance claim.",
            "Checkpoint pretraining overlap with ETTh1 is unknown.",
            "Information sets are intentionally different tasks; this is not a common-information leaderboard.",
            "Static features and joint multi-series requests remain unsupported.",
            "Counterfactual and mask probes are not scored as lawful real-data windows.",
        ],
    }
    path = output / "audit.json"
    from huggingface_hub import hf_hub_download
    import fev.metrics

    weights = hf_hub_download(
        MODEL_ID, "model.safetensors", revision=MODEL_REVISION, local_files_only=True
    )
    if _file_sha(weights) != MODEL_WEIGHTS_SHA256:
        raise ValueError("real checkpoint weights differ from the pinned Hub blob.")
    result["environment"]["official_scorer_source_sha256"] = _file_sha(fev.metrics.__file__)
    path.write_text(_json(result) + "\n")
    verification = verify_study(path, official=True)
    result["verification"] = verification
    path.write_text(_json(result) + "\n")
    if verification["failed_jobs"]:
        raise RuntimeError(
            "study contains failed cells; see retained denominator and errors in audit.json."
        )
    manifest = native_backend_manifest(result)
    (output / "backend_smoke.json").write_text(_json(manifest) + "\n")
    return result


def native_backend_manifest(audit):
    """Existing verification schema, explicitly scoped to the actual native run."""
    row = next(row for row in audit["records"] if row["arm"] == "calendar_future_known")
    forecast = forecast_result_from_artifact_bytes(row["forecast_artifact_json"].encode())
    manifest = {
        "schema_version": 1,
        "evidence_kind": "backend_checkpoint_smoke",
        "model_name": "chronos2_direct",
        "model_id": MODEL_ID,
        "created_at_utc": audit["created_at_utc"],
        "repository": audit["repository"],
        "environment": audit["environment"],
        "request": {
            "context_shape": [168, 1],
            "history_shape": [168, 11],
            "context_shape_semantics": "target history; covariates in history_shape",
            "horizon": 24,
            "quantiles": [0.1, 0.5, 0.9],
            "frequency": "h",
            "adapter_kwargs": row["model_route"]["adapter_kwargs"],
        },
        "response": {
            "point_shape": list(forecast.point.shape),
            "quantiles_shape": list(forecast.quantiles.shape),
            "finite_outputs": bool(
                np.isfinite(forecast.point).all() and np.isfinite(forecast.quantiles).all()
            ),
            "point_kind": forecast.point_kind.value,
            "forecast_semantics": {
                "input_layout": forecast.semantics.input_layout.value,
                "cross_feature_semantics": forecast.semantics.cross_feature_semantics.value,
                "uncertainty_source": forecast.semantics.uncertainty_source.value,
                "uses_future_covariates": forecast.semantics.uses_future_covariates,
            },
            "metadata": forecast.metadata,
        },
        "checks": {
            "real_package_import": "passed",
            "checkpoint_smoke": "passed",
            "clean_environment_reproduction": "passed"
            if audit["environment"]["clean_environment_attested"]
            else "not_run",
            "real_data_protocol": "passed",
        },
        "status": "passed",
        "elapsed_seconds": audit["elapsed_seconds"],
        "study_scope": "eight predeclared ETTh1 windows, 48 jobs, seven mechanism probes",
        "audit_verification": audit["verification"],
        "limitations": audit["limitations"],
    }
    validate_evidence_manifest(manifest)
    return manifest


def verify_study(path: Path, *, official=False):
    """Rebuild request/job identity and rescore saved bytes, without model inference."""
    raw = json.loads(path.read_text())
    if official:
        import fev.metrics

        if metadata.version("fev") != raw["environment"]["packages"]["fev"] or (
            _file_sha(fev.metrics.__file__) != raw["environment"]["official_scorer_source_sha256"]
        ):
            raise ValueError("official scorer version/source differs from recorded FEV.")
    if raw["schema_version"] != 1 or raw["study_kind"] != "real_checkpoint_information_ablation":
        raise ValueError("unsupported native study schema.")
    if len(raw["records"]) != raw["expected_jobs"]:
        raise ValueError("audit must retain every expected cell.")
    expected = {}
    for experiment in raw["experiments"]:
        if _sha(_json(experiment["plan"]).encode()) != experiment["plan_fingerprint"]:
            raise ValueError("saved experiment plan identity mismatch.")
        cells = experiment["plan"]["cells"]
        if len(cells) != experiment["expected_cells"]:
            raise ValueError("saved experiment denominator mismatch.")
        for cell in cells:
            cell_id = _sha(
                _json(
                    _cell_identity_payload(
                        **{
                            key: cell[key]
                            for key in (
                                "benchmark_case_fingerprint",
                                "sut_fingerprint",
                                "repetition_id",
                                "request_fingerprint",
                                "expected_job_id",
                            )
                        }
                    )
                ).encode()
            )
            if cell_id in expected:
                raise ValueError("duplicate expected cell.")
            expected[cell_id] = cell
    if {row["cell_id"] for row in raw["records"]} != set(expected):
        raise ValueError("audit cell membership does not match saved plans.")
    seen, max_difference, successful = set(), 0.0, 0
    for row in raw["records"]:
        if row["cell_id"] in seen:
            raise ValueError("duplicate experiment cell in audit.")
        seen.add(row["cell_id"])
        if row["status"] != "evaluated":
            continue
        request = forecast_request_from_dict(json.loads(row["request_json"]))
        _verify_request_task(request, raw["task_specs"][request.task_fingerprint])
        route_raw = row["model_route"]
        route = ModelRoute.from_dict(
            route_raw["model_name"],
            model_id=route_raw["model_id"],
            adapter_kwargs=route_raw["adapter_kwargs"],
        )
        job = ForecastJob(row["run_id"], request, route)
        if job.job_id != row["job_id"] or job.request_fingerprint != row["request_fingerprint"]:
            raise ValueError("saved job/request identity mismatch.")
        cell = expected[row["cell_id"]]
        if (
            job.job_id != cell["expected_job_id"]
            or job.request_fingerprint != cell["request_fingerprint"]
            or route.fingerprint() != row["model_route_fingerprint"]
            or job.runtime_policy.fingerprint() != row["runtime_policy_fingerprint"]
        ):
            raise ValueError("saved cell/route identity mismatch.")
        artifact = row["forecast_artifact_json"].encode()
        if _sha(artifact) != row["forecast_artifact_sha256"]:
            raise ValueError("saved forecast digest mismatch.")
        forecast = forecast_result_from_artifact_bytes(artifact)
        if "backend_input_json" in row:
            doc = chronos2_payload_document(chronos2_request_payload(request), request)
            if (
                _json(doc) != row["backend_input_json"]
                or _sha(_json(doc).encode()) != forecast.metadata["backend_input_sha256"]
            ):
                raise ValueError("saved native backend input mismatch.")
            if forecast.metadata["resolved_revision"] != raw["checkpoint"]["revision"]:
                raise ValueError("saved checkpoint identity mismatch.")
        target = EvaluationTarget.from_bytes(_json(row["target"]).encode())
        if target.fingerprint() != row["target_fingerprint"]:
            raise ValueError("saved target identity mismatch.")
        evaluation = EvaluationRequest(
            row["run_id"],
            row["job_id"],
            row["task_fingerprint"],
            row["request_fingerprint"],
            row["model_route_fingerprint"],
            row["runtime_policy_fingerprint"],
            request.series_key,
            request.origin,
            "forecast.json",
            row["forecast_artifact_sha256"],
            request,
            forecast,
            target,
        )
        metrics = evaluate_request(evaluation, PLAN)
        if [m.to_dict() for m in metrics] != row["metrics"]:
            raise ValueError("replayed metric records differ from saved evidence.")
        if (
            build_evaluation_evidence(row["run_id"], PLAN, metrics).evidence_id
            != row["evaluation_evidence_id"]
        ):
            raise ValueError("evaluation evidence identity mismatch.")
        if official:
            official_values = _official_scores(
                target.values, forecast, request.history[list(request.target_columns)].to_numpy()
            )
            actual = {m.metric_name: m.value for m in metrics}
            differences = [abs(value - actual[name]) for name, value in official_values.items()]
            if not np.isfinite(differences).all() or max(differences) > 1e-10:
                raise ValueError("official FEV scorer differs on a univariate saved prediction.")
            max_difference = max(max_difference, *differences)
        successful += 1
    if _summarize(raw["records"]) != raw["summary"]:
        raise ValueError("summary is not reproducible from metric records.")
    if official:
        for arm, summary in raw["summary"]["arms"].items():
            rows = [
                row for row in raw["records"] if row["arm"] == arm and row["status"] == "evaluated"
            ]
            forecasts = [
                forecast_result_from_artifact_bytes(row["forecast_artifact_json"].encode())
                for row in rows
            ]
            combined = SimpleNamespace(
                point=np.stack([f.point for f in forecasts]),
                quantiles=np.stack([f.quantiles for f in forecasts]),
                quantile_levels=forecasts[0].quantile_levels,
            )
            truth = np.stack([np.asarray(row["target"]["values"]) for row in rows])
            histories = [
                forecast_request_from_dict(json.loads(row["request_json"])) for row in rows
            ]
            history = np.stack([r.history[list(r.target_columns)].to_numpy() for r in histories])
            scores = _official_scores(truth, combined, history)
            for name, value in scores.items():
                difference = abs(value - summary["values"][name])
                if not np.isfinite(difference) or difference > 1e-10:
                    raise ValueError("pooled official FEV score differs from internal summary.")
                max_difference = max(max_difference, difference)
    if "error" in raw["probes"]:
        raise ValueError("saved checkpoint probes failed: " + raw["probes"]["error"])
    probes = {}
    for row in raw["probes"]["records"]:
        request = forecast_request_from_dict(json.loads(row["request_json"]))
        _verify_request_task(request, row["task_spec"])
        if forecast_request_fingerprint(request) != row["request_fingerprint"]:
            raise ValueError("probe request identity mismatch.")
        artifact = row["forecast_artifact_json"].encode()
        if _sha(artifact) != row["forecast_artifact_sha256"]:
            raise ValueError("probe forecast digest mismatch.")
        forecast = forecast_result_from_artifact_bytes(artifact)
        forecast.validate_request_alignment(request)
        doc = chronos2_payload_document(chronos2_request_payload(request), request)
        if _json(doc) != row["backend_input_json"] or (
            _sha(_json(doc).encode()) != forecast.metadata["backend_input_sha256"]
        ):
            raise ValueError("probe backend input mismatch.")
        if forecast.metadata["resolved_revision"] != raw["checkpoint"]["revision"]:
            raise ValueError("probe checkpoint identity mismatch.")
        if row["label"] in probes:
            raise ValueError("duplicate probe label.")
        probes[row["label"]] = forecast
    a, b = probes["masked_nan"], probes["masked_hidden_finite"]
    np.testing.assert_array_equal(a.point, b.point)
    np.testing.assert_array_equal(a.quantiles, b.quantiles)
    if a.metadata["backend_input_sha256"] != b.metadata["backend_input_sha256"]:
        raise ValueError("hidden masked values altered native input.")
    a, b = probes["joint_OT_HUFL"], probes["joint_HUFL_OT"]
    np.testing.assert_allclose(a.point, b.point[:, ::-1], rtol=1e-5, atol=1e-5)
    np.testing.assert_allclose(a.quantiles, b.quantiles[:, :, ::-1], rtol=1e-5, atol=1e-5)
    if probes["point_only"].quantiles.shape != (0, 24, 1):
        raise ValueError("point-only probe has an invalid quantile axis.")
    future_delta = float(
        np.max(
            np.abs(
                probes["original_future"].point - probes["counterfactual_future_probe_only"].point
            )
        )
    )
    if (
        future_delta <= 1e-6
        or future_delta != raw["probes"]["future_counterfactual_max_abs_point_change"]
    ):
        raise ValueError("future information sensitivity was not reproduced.")
    edge_case = None
    if official:
        from fev.metrics import RMSE
        from tsfm_lab.evaluation.records import ReductionKind, finalize_reduction

        truth = np.zeros((1, 1, 2), dtype=np.float64)
        prediction = np.asarray([[[1.0, 9.0]]])
        fev_value = RMSE().compute(
            y_true=truth,
            y_pred=prediction,
            y_past=np.zeros((1, 2, 2)),
            y_past_lengths=np.array([2]),
            q_pred=np.zeros((1, 1, 2, 0)),
            seasonality=1,
            quantile_levels=[],
        )
        internal_value = finalize_reduction(ReductionKind.ROOT_MEAN, numerator=82.0, normalizer=2.0)
        edge_case = {
            "fev_mean_target_rmse": fev_value,
            "internal_pooled_rmse": internal_value,
            "definitions_match_for_multiple_targets": False,
        }
        assert fev_value == 5.0 and np.isclose(internal_value, np.sqrt(41.0))
    return {
        "verified_jobs": successful,
        "failed_jobs": raw["expected_jobs"] - successful,
        "official_fev": official,
        "official_fev_version": metadata.version("fev") if official else None,
        "official_fev_max_abs_difference": max_difference if official else None,
        "official_fev_scope": "univariate per-window and pooled N=8 MAE/RMSE/WQL",
        "multitarget_rmse_boundary": edge_case,
    }


def _verify_request_task(request, task):
    if _sha(_json(task).encode()) != request.task_fingerprint:
        raise ValueError("saved task definition does not match request task identity.")
    spec = task["dataset"]
    for name in ("target_columns", "past_covariates", "future_covariates"):
        if tuple(spec[name]) != getattr(request, name):
            raise ValueError("request variable roles differ from its task definition.")
    if task["horizon"] != request.horizon or tuple(task["quantiles"]) != request.quantiles:
        raise ValueError("request output contract differs from its task definition.")
    if task["context_length"] != len(request.history) or spec["frequency"] != request.frequency:
        raise ValueError("request context/frequency differs from its task definition.")
    for rule in task["availability"]["rules"]:
        visible = np.ones(len(request.history), dtype=bool)
        lag = rule["publication_lag_steps"]
        if lag:
            visible[-lag:] = False
        np.testing.assert_array_equal(
            visible, request.history_available[rule["feature"]].to_numpy()
        )
