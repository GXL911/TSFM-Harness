"""Read-only historical v1 ETT archive verification.

New experiment orchestration belongs in ``tsfm_lab.study``.

This is an information-set ablation, not an official ETT/FEV benchmark or a
claim that ETTh1 was absent from checkpoint pretraining.
"""

from __future__ import annotations

import hashlib
import json
from math import fsum
from collections import defaultdict
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tsfm_lab._internal.canonical import canonical_json, sha256_bytes
from tsfm_lab.adapters.chronos2_direct import (
    chronos2_payload_document,
    chronos2_request_payload,
)
from tsfm_lab.benchmark.control import (
    _cell_identity_payload,
)
from tsfm_lab.core.forecast_artifact import (
    forecast_result_from_artifact_bytes,
)
from tsfm_lab.evaluation.aggregation import aggregate_metric_records
from tsfm_lab.evaluation.contracts import (
    EvaluationRequest,
    EvaluationTarget,
)
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.evidence import build_evaluation_evidence
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.runtime.codec import (
    forecast_request_fingerprint,
    forecast_request_from_dict,
)
from tsfm_lab.runtime.job import ForecastJob, ModelRoute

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
            "elapsed_seconds": fsum(row["elapsed_seconds"] for row in rows),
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
