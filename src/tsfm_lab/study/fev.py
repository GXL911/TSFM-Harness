"""Bounded official FEV Task/window/summary differential, on saved predictions.

This is a protocol comparison on user CSV data, not an official FEV benchmark
population. Deliberately reject scopes whose semantics are not proven equal.
"""

from __future__ import annotations

from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab.evaluation.contracts import build_evaluation_request
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study.config import load_source
from tsfm_lab.study.artifacts import run_id_for
from tsfm_lab.study.frozen import load_frozen
from tsfm_lab.study.replay import verify_study


def compare_fev_study(output):
    """Verify exact inputs/truth and official window-macro MAE/RMSE/WQL.

    Supported: one series, one target, regular explicit origins, no publication
    lags/static features, finite source data. FEV is an optional dependency.
    """
    import fev
    import fev.metrics
    import fev.task
    import fev.utils
    import datasets

    output = Path(output)
    summary = verify_study(output)
    if summary["failures"]:
        raise ValueError(
            "FEV differential requires all configured predictions to be committed and evaluated."
        )
    _, compiled = load_frozen(output)
    runtime = FileRunStore(output / "runtime")
    comparisons = []
    max_difference = 0.0
    with TemporaryDirectory(prefix="tsfm-study-fev-") as directory:
        parquet_sources = {}
        for key, source in compiled.sources.items():
            frame, _, _ = load_source({k: v for k, v in source.items() if k != "row_count"}, output)
            if source.get("series_id_columns"):
                raise ValueError("FEV study differential currently covers one series only.")
            if "__study_id" in frame:
                raise ValueError("source contains reserved FEV conversion column.")
            frame["__study_id"] = key
            path = Path(directory) / f"{key}.parquet"
            frame.to_parquet(path, index=False)
            parquet_sources[key] = path
        for plan in compiled.plans:
            for case in plan.experiment.benchmark.cases:
                spec = compiled.tasks[case.case_id]
                requests = sorted(
                    compiled.requests[case.case_id], key=lambda r: r.origin.target_start_index
                )
                if (
                    len(spec.dataset.target_columns) != 1
                    or spec.dataset.static_features
                    or any(r.publication_lag_steps for r in spec.availability.rules)
                ):
                    raise ValueError(
                        "FEV differential excludes multivariate targets, static features and publication lags."
                    )
                origins = [r.origin.target_start_index for r in requests]
                steps = np.diff(origins)
                if steps.size and not np.all(steps == steps[0]):
                    raise ValueError("FEV Task differential requires evenly spaced origins.")
                extra_metrics = ["RMSE"] + (["WQL"] if spec.quantiles else [])
                task = fev.Task(
                    dataset_path=str(parquet_sources[spec.dataset.dataset_id]),
                    task_name=case.case_id,
                    horizon=spec.horizon,
                    num_windows=len(origins),
                    initial_cutoff=origins[0],
                    window_step_size=int(steps[0]) if steps.size else spec.horizon,
                    min_context_length=spec.context_length or 1,
                    max_context_length=spec.context_length,
                    seasonality=24,
                    eval_metric="MAE",
                    extra_metrics=extra_metrics,
                    quantile_levels=list(spec.quantiles),
                    id_column="__study_id",
                    timestamp_column=spec.dataset.time_column,
                    target=spec.dataset.target_columns[0],
                    past_dynamic_columns=list(spec.dataset.past_covariates),
                    known_dynamic_columns=list(spec.dataset.future_covariates),
                )
                # FEV 0.10 requires a positive num_proc; datasets 4.4.1 even
                # starts a process manager for 1. Run exactly the upstream map
                # callbacks serially during loading, without changing data,
                # window construction or scoring. This scoped override is
                # recorded in the comparison's provenance.
                original_map = datasets.Dataset.map

                def serial_map(dataset, *args, **kwargs):
                    kwargs["num_proc"] = None
                    return original_map(dataset, *args, **kwargs)

                with patch.object(datasets.Dataset, "map", serial_map):
                    task.load_full_dataset(num_proc=1)
                cells = {
                    cell.request_fingerprint: cell
                    for cell in plan.cells
                    if cell.benchmark_case_id == case.case_id
                }
                predictions, checked = [], []
                target_column = spec.dataset.target_columns[0]
                for request, window in zip(requests, task.iter_windows(num_proc=1), strict=True):
                    past, future = window.get_input_data()
                    truth = window.get_ground_truth()
                    if len(past) != 1 or len(future) != 1 or len(truth) != 1:
                        raise ValueError("FEV Task changed the series denominator.")
                    # Read original Arrow values, avoiding HF's numpy-format
                    # convenience float32 conversion. FEV scoring also reads
                    # its Arrow table directly.
                    past_row = past.with_format(None)[0]
                    future_row = future.with_format(None)[0]
                    truth_row = truth.with_format(None)[0]
                    for column in request.history.columns:
                        np.testing.assert_array_equal(
                            np.asarray(past_row[column], dtype=np.float64),
                            request.history[column].to_numpy(dtype=np.float64),
                        )
                    for column in request.future_known.columns:
                        np.testing.assert_array_equal(
                            np.asarray(future_row[column], dtype=np.float64),
                            request.future_known[column].to_numpy(dtype=np.float64),
                        )
                    if set(future.column_names) != {
                        "__study_id",
                        spec.dataset.time_column,
                        *spec.dataset.future_covariates,
                    }:
                        raise ValueError("official FEV future input contains unexpected roles.")
                    cell = cells[forecast_request_fingerprint(request)]
                    target = compiled.targets[cell.request_fingerprint]
                    np.testing.assert_array_equal(
                        np.asarray(truth_row[target_column], dtype=np.float64), target.values[:, 0]
                    )
                    if (
                        pd.Timestamp(future_row[spec.dataset.time_column][0]).isoformat()
                        != request.origin.timestamp
                    ):
                        raise ValueError(
                            "FEV window origin timestamp differs from the stored request."
                        )
                    evaluation = build_evaluation_request(
                        runtime, run_id_for(plan), cell.expected_job_id, target
                    )
                    forecast = evaluation.forecast
                    prediction = {"predictions": forecast.point[:, 0].astype(np.float64).tolist()}
                    prediction.update(
                        {
                            str(level): forecast.quantiles[i, :, 0].astype(np.float64).tolist()
                            for i, level in enumerate(forecast.quantile_levels)
                        }
                    )
                    predictions.append([prediction])
                    checked.append(
                        {
                            "origin_index": request.origin.target_start_index,
                            "request_fingerprint": cell.request_fingerprint,
                            "forecast_artifact_sha256": evaluation.forecast_artifact_sha256,
                            "target_fingerprint": target.fingerprint(),
                        }
                    )
                official = task.evaluation_summary(
                    predictions, model_name=plan.experiment.suts[0].sut_id
                )
                group = next(
                    g
                    for g in summary["groups"]
                    if g["case_id"] == case.case_id
                    and g["model_key"] == plan.experiment.suts[0].sut_id
                )
                metric_pairs = []
                for internal_name, official_name in (
                    ("mae", "MAE"),
                    ("rmse", "RMSE"),
                    ("mean_weighted_quantile_loss", "WQL"),
                ):
                    if official_name not in official:
                        continue
                    metric = next(
                        (
                            m
                            for m in group["metrics"]
                            if m["spec"]["name"] == internal_name and not m["spec"].get("params")
                        ),
                        None,
                    )
                    if metric is None or metric["macro"] is None:
                        raise ValueError(
                            "internal study lacks the metric requested by official FEV."
                        )
                    value = metric["macro"]["value"]
                    difference = abs(value - official[official_name])
                    if difference > 1e-10:
                        raise ValueError(
                            f"official FEV Task summary differs for {case.case_id}: {official_name}."
                        )
                    max_difference = max(max_difference, difference)
                    metric_pairs.append(
                        {
                            "metric": internal_name,
                            "official": official[official_name],
                            "internal_window_macro": value,
                            "internal_micro": metric["micro"]["value"],
                            "absolute_difference": difference,
                        }
                    )
                comparisons.append(
                    {
                        "case_id": case.case_id,
                        "model_key": group["model_key"],
                        "checked_windows": checked,
                        "metrics": metric_pairs,
                        "official_task": {
                            **task.to_dict(),
                            "dataset_path": f"retained CSV {spec.dataset.dataset_id} converted to local parquet",
                        },
                        "official_num_forecasts": official["num_forecasts"],
                    }
                )
    return {
        "schema_version": 1,
        "frozen_fingerprint": summary["frozen_fingerprint"],
        "fev_version": metadata.version("fev"),
        "official_source_sha256": {
            module.__name__: sha256_bytes(Path(module.__file__).read_bytes())
            for module in (fev.task, fev.metrics, fev.utils)
        },
        "scope": "official FEV Task -> window -> lawful inputs/truth -> evaluation_summary, on retained single-target CSV study data",
        "official_benchmark_population": False,
        "preprocessing_execution": "scoped Dataset.map wrapper passes num_proc=None during official Task loading; upstream callbacks, windows and scorers are unchanged",
        "aggregation": "official Task averages per-window scores; compared with internal macro",
        "checked_groups": len(comparisons),
        "checked_forecasts": sum(len(c["checked_windows"]) for c in comparisons),
        "max_absolute_difference": max_difference,
        "comparisons": comparisons,
    }
