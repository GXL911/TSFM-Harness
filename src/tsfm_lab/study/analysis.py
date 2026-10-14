"""Pure descriptive analysis over verified outcomes and canonical metric records."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from math import fsum

import numpy as np

from tsfm_lab.evaluation.aggregation import AggregationMode, aggregate_metric_records
from tsfm_lab.study.outcomes import StudyOutcome


def summarize_costs(plan, model_rows):
    model_key = plan.experiment.suts[0].sut_id
    successful = [r for r in model_rows if r.status in {"evaluated", "score_failed"}]
    cold = [r.elapsed_seconds for r in successful if not r.cache_hit]
    warm = [r.elapsed_seconds for r in successful if r.cache_hit]
    return {
        "model_key": model_key,
        "route": plan.experiment.suts[0].model_route.to_dict(),
        "expected_cells": len(model_rows),
        "timed_calls": len(successful),
        "cold_calls": len(cold),
        "cold_seconds": cold,
        "warm_calls": len(warm),
        "warm_median_seconds": float(np.median(warm)) if warm else None,
        "warm_total_seconds": fsum(warm),
        "scope": "provider execution; cold includes adapter/checkpoint loading; excludes scoring and persistence",
    }


def summarize_case(compiled, case, model_key, model_rows):
    selected = [r for r in model_rows if r.case_id == case.case_id]
    good = [r for r in selected if r.status == "evaluated"]
    metric_summaries = []
    for spec in case.evaluation_plan.metrics:
        records = [
            m for r in good for m in r.metrics if m.metric_spec_fingerprint == spec.fingerprint()
        ]
        computed = [m for m in records if m.is_computed]
        aggregates = {}
        for mode in (AggregationMode.MICRO, AggregationMode.MACRO):
            result = aggregate_metric_records(computed, mode=mode)
            if len(result) > 1:
                raise ValueError("study group contains incompatible scoring identities.")
            aggregates[mode.value] = result[0].to_dict() if result else None
        metric_summaries.append(
            {
                "spec": spec.identity_payload(),
                "spec_fingerprint": spec.fingerprint(),
                "expected_windows": len(selected),
                "computed_windows": len(computed),
                "status_counts": dict(Counter(m.status.value for m in records)),
                "missing_windows": len(selected) - len(records),
                "noncomputed": [
                    {"job_id": m.job_id, "reason": m.reason} for m in records if not m.is_computed
                ],
                **aggregates,
            }
        )
    step_groups = []
    horizon = compiled.tasks[case.case_id].horizon
    width = compiled.config.get("step_group_size", 1)
    for start in range(0, horizon, width):
        stop = min(start + width, horizon)
        for feature_index, feature in enumerate(
            compiled.tasks[case.case_id].dataset.target_columns
        ):
            errors = [
                r.forecast.point[start:stop, feature_index].astype(np.float64)
                - r.target.values[start:stop, feature_index]
                for r in good
            ]
            values = np.concatenate(errors) if errors else np.array([])
            step_groups.append(
                {
                    "steps": [start + 1, stop],
                    "feature": feature,
                    "expected_windows": len(selected),
                    "scored_windows": len(good),
                    "scalar_count": int(values.size),
                    "mae": float(np.mean(np.abs(values))) if values.size else None,
                    "rmse": float(np.sqrt(np.mean(values**2))) if values.size else None,
                    "bias_prediction_minus_truth": float(np.mean(values)) if values.size else None,
                }
            )
    return {
        "case_id": case.case_id,
        "model_key": model_key,
        "task_fingerprint": compiled.tasks[case.case_id].fingerprint(),
        "source_id": compiled.tasks[case.case_id].dataset.dataset_id,
        "expected_windows": len(selected),
        "evaluated_windows": len(good),
        "status_counts": dict(Counter(r.status for r in selected)),
        "point_kinds": sorted({r.forecast.point_kind.value for r in good}),
        "forecast_semantics": [asdict(r.forecast.semantics) for r in good[:1]],
        "quantile_levels": [
            list(levels) for levels in sorted({tuple(r.forecast.quantile_levels) for r in good})
        ],
        "metrics": metric_summaries,
        "step_groups": step_groups,
    }


def summarize_comparison(compiled, comparison, rows):
    sides = []
    for side in ("left", "right"):
        endpoint = comparison[side]
        sides.append(
            {
                r.pair_key: r
                for r in rows
                if r.case_id == endpoint["case_id"] and r.model_key == endpoint["model_key"]
            }
        )
    pairs = []
    for key, left in sides[0].items():
        right = sides[1][key]
        pair = {
            "series_key": list(key[0]),
            "origin_index": key[1],
            "left_cell_id": left.cell_id,
            "right_cell_id": right.cell_id,
            "left_status": left.status,
            "right_status": right.status,
            "metrics": [],
        }
        if left.status == right.status == "evaluated":
            right_metrics = {m.metric_spec_fingerprint: m for m in right.metrics}
            for metric in left.metrics:
                other = right_metrics[metric.metric_spec_fingerprint]
                if metric.is_computed and other.is_computed:
                    pair["metrics"].append(
                        {
                            "name": metric.metric_name,
                            "spec_fingerprint": metric.metric_spec_fingerprint,
                            "left": metric.value,
                            "right": other.value,
                            "right_minus_left": other.value - metric.value,
                            "left_record_id": metric.record_id,
                            "right_record_id": other.record_id,
                        }
                    )
        pairs.append(pair)
    differences = []
    for spec in next(iter(compiled.cases.values())).evaluation_plan.metrics:
        deltas = [
            m["right_minus_left"]
            for p in pairs
            for m in p["metrics"]
            if m["spec_fingerprint"] == spec.fingerprint()
        ]
        differences.append(
            {
                "metric": spec.name,
                "spec_fingerprint": spec.fingerprint(),
                "paired_windows": len(deltas),
                "expected_windows": len(pairs),
                "mean_window_difference": float(np.mean(deltas)) if deltas else None,
                "right_wins": sum(d < 0 for d in deltas),
                "ties": sum(d == 0 for d in deltas),
                "right_losses": sum(d > 0 for d in deltas),
            }
        )
    return {
        **comparison,
        "pairs": pairs,
        "differences": differences,
        "inference": "descriptive paired windows; no independent-step assumption or significance claim",
    }


def summarize(compiled, rows: list[StudyOutcome]):
    groups, costs = [], []
    for plan in compiled.plans:
        model_key = plan.experiment.suts[0].sut_id
        model_rows = [r for r in rows if r.model_key == model_key]
        costs.append(summarize_costs(plan, model_rows))
        groups.extend(
            summarize_case(compiled, case, model_key, model_rows)
            for case in plan.experiment.benchmark.cases
        )
    comparisons = [
        summarize_comparison(compiled, comparison, rows)
        for comparison in compiled.config.get("comparisons", [])
    ]
    return {
        "expected_cells": len(rows),
        "status_counts": dict(Counter(r.status for r in rows)),
        "groups": groups,
        "costs": costs,
        "comparisons": comparisons,
        "failures": [
            {
                k: getattr(r, k)
                for k in (
                    "run_id",
                    "cell_id",
                    "case_id",
                    "model_key",
                    "job_id",
                    "status",
                    "error_type",
                    "error",
                )
            }
            for r in rows
            if r.status != "evaluated"
        ],
        "aggregation": {
            "micro": "combine sufficient statistics within one source/task/model/metric, then finalize",
            "macro": "arithmetic mean of computed per-window metric values",
            "cross_source": "no raw-error pooling across sources or target units",
            "sample_unit": "series/origin window; scalar_count counts measurements, not independent samples",
        },
        "limitations": compiled.config.get("limitations", []),
    }
