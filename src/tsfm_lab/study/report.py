"""Descriptive reports that retain the complete planned denominator."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict

import numpy as np

from tsfm_lab.evaluation.aggregation import AggregationMode, aggregate_metric_records
from tsfm_lab.study.config import _pair_key


def summarize(compiled, rows):
    groups, costs = [], []
    for plan in compiled.plans:
        model_key = plan.experiment.suts[0].sut_id
        model_rows = [r for r in rows if r["model_key"] == model_key]
        successful = [r for r in model_rows if r["status"] in {"evaluated", "score_failed"}]
        cold = [r["elapsed_seconds"] for r in successful if not r["cache_hit"]]
        warm = [r["elapsed_seconds"] for r in successful if r["cache_hit"]]
        costs.append(
            {
                "model_key": model_key,
                "route": plan.experiment.suts[0].model_route.to_dict(),
                "expected_cells": len(model_rows),
                "timed_calls": len(successful),
                "cold_calls": len(cold),
                "cold_seconds": cold,
                "warm_calls": len(warm),
                "warm_median_seconds": float(np.median(warm)) if warm else None,
                "warm_total_seconds": float(sum(warm)),
                "scope": "provider execution; cold includes adapter/checkpoint loading; excludes scoring and persistence",
            }
        )
        for case in plan.experiment.benchmark.cases:
            selected = [r for r in model_rows if r["case_id"] == case.case_id]
            good = [r for r in selected if r["status"] == "evaluated"]
            metric_summaries = []
            for spec in case.evaluation_plan.metrics:
                records = [
                    m
                    for r in good
                    for m in r["metrics_objects"]
                    if m.metric_spec_fingerprint == spec.fingerprint()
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
                            {"job_id": m.job_id, "reason": m.reason}
                            for m in records
                            if not m.is_computed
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
                        r["forecast"].point[start:stop, feature_index].astype(np.float64)
                        - r["target"].values[start:stop, feature_index]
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
                            "bias_prediction_minus_truth": float(np.mean(values))
                            if values.size
                            else None,
                        }
                    )
            groups.append(
                {
                    "case_id": case.case_id,
                    "model_key": model_key,
                    "task_fingerprint": compiled.tasks[case.case_id].fingerprint(),
                    "source_id": compiled.tasks[case.case_id].dataset.dataset_id,
                    "expected_windows": len(selected),
                    "evaluated_windows": len(good),
                    "status_counts": dict(Counter(r["status"] for r in selected)),
                    "point_kinds": sorted({r["forecast"].point_kind.value for r in good}),
                    "forecast_semantics": [asdict(r["forecast"].semantics) for r in good[:1]],
                    "quantile_levels": [
                        list(levels)
                        for levels in sorted({tuple(r["forecast"].quantile_levels) for r in good})
                    ],
                    "metrics": metric_summaries,
                    "step_groups": step_groups,
                }
            )
    comparisons = []
    for comparison in compiled.config.get("comparisons", []):
        sides = []
        for side in ("left", "right"):
            endpoint = comparison[side]
            sides.append(
                {
                    _pair_key(r["request"]): r
                    for r in rows
                    if r["case_id"] == endpoint["case_id"]
                    and r["model_key"] == endpoint["model_key"]
                }
            )
        pairs = []
        for key, left in sides[0].items():
            right = sides[1][key]
            pair = {
                "series_key": list(key[0]),
                "origin_index": key[1],
                "left_cell_id": left["cell_id"],
                "right_cell_id": right["cell_id"],
                "left_status": left["status"],
                "right_status": right["status"],
                "metrics": [],
            }
            if left["status"] == right["status"] == "evaluated":
                right_metrics = {m.metric_spec_fingerprint: m for m in right["metrics_objects"]}
                for metric in left["metrics_objects"]:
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
        comparisons.append(
            {
                **comparison,
                "pairs": pairs,
                "differences": differences,
                "inference": "descriptive paired windows; no independent-step assumption or significance claim",
            }
        )
    return {
        "expected_cells": len(rows),
        "status_counts": dict(Counter(r["status"] for r in rows)),
        "groups": groups,
        "costs": costs,
        "comparisons": comparisons,
        "failures": [
            {
                k: r.get(k)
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
            if r["status"] != "evaluated"
        ],
        "aggregation": {
            "micro": "combine sufficient statistics within one source/task/model/metric, then finalize",
            "macro": "arithmetic mean of computed per-window metric values",
            "cross_source": "no raw-error pooling across sources or target units",
            "sample_unit": "series/origin window; scalar_count counts measurements, not independent samples",
        },
        "limitations": compiled.config.get("limitations", []),
    }


def render_markdown(config, summary):
    counts = summary["status_counts"]
    lines = [
        f"# {config['name']}",
        "",
        config.get("description", ""),
        "",
        f"Planned cells: **{summary['expected_cells']}**. Status counts: `{counts}`.",
        "",
        "Required metric and execution completeness is checked per model run in report.json. This automatic completeness check is separate from project acceptance review.",
        "",
        "## Scores",
        "",
        "Micro pools sufficient statistics; macro averages window scores. Sources stay separate. Missing or undefined metrics keep their denominators.",
        "",
        "| Source / case | Model | Windows | Point source | Metric | Micro | Window macro |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for group in summary["groups"]:
        for metric in group["metrics"]:

            def value(mode):
                raw = metric[mode]
                return f"{raw['value']:.6f}" if raw else "N/A"

            lines.append(
                f"| {group['source_id']} / {group['case_id']} | {group['model_key']} | {metric['computed_windows']}/{metric['expected_windows']} | {', '.join(group['point_kinds']) or 'N/A'} | {metric['spec']['name']} | {value('micro')} | {value('macro')} |"
            )
    lines += [
        "",
        "## Paired comparisons",
        "",
        "Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.",
        "",
        "| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |",
        "| --- | --- | --- | --- | --- |",
    ]
    for comparison in summary["comparisons"]:
        for diff in comparison["differences"]:
            mean = diff["mean_window_difference"]
            value = f"{mean:+.6f}" if mean is not None else "N/A"
            lines.append(
                f"| {comparison['name']} | {diff['metric']} | {diff['paired_windows']}/{diff['expected_windows']} | {value} | {diff['right_wins']} / {diff['ties']} / {diff['right_losses']} |"
            )
    lines += [
        "",
        "## Execution costs",
        "",
        "Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.",
        "",
        "| Model | Cold calls / seconds | Warm calls | Warm median seconds |",
        "| --- | --- | --- | --- |",
    ]
    for cost in summary["costs"]:
        cold = ", ".join(f"{s:.6f}" for s in cost["cold_seconds"]) or "N/A"
        warm = cost["warm_median_seconds"]
        lines.append(
            f"| {cost['model_key']} | {cost['cold_calls']} / {cold} | {cost['warm_calls']} | {warm:.6f} |"
            if warm is not None
            else f"| {cost['model_key']} | {cost['cold_calls']} / {cold} | 0 | N/A |"
        )
    lines += [
        "",
        "## Error by prediction step and target",
        "",
        "| Case | Model | Target | Steps | Windows | MAE | RMSE | Bias |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for group in summary["groups"]:
        for step in group["step_groups"]:

            def fmt(key):
                return f"{step[key]:.6f}" if step[key] is not None else "N/A"

            lines.append(
                f"| {group['case_id']} | {group['model_key']} | {step['feature']} | {step['steps'][0]}–{step['steps'][1]} | {step['scored_windows']}/{step['expected_windows']} | {fmt('mae')} | {fmt('rmse')} | {fmt('bias_prediction_minus_truth')} |"
            )
    lines += ["", "## Failures", ""]
    lines.extend(
        f"- {r['case_id']} / {r['model_key']} / {r['job_id']}: {r['error_type']}: {r['error']}"
        for r in summary["failures"]
    )
    if not summary["failures"]:
        lines.append("None.")
    lines += [
        "",
        "## Scope and replay",
        "",
        "Probabilistic availability and native forecast semantics are saved in report.json. A point-only forecast leaves quantile metrics explicitly not applicable; baseline quantiles may be synthetic.",
        "",
        "Replay recomputes legal windows from retained source CSVs, verifies the frozen plan and durable events, and scores the committed predictions without loading a model. report.json contains record IDs, full paired results and metric status counts.",
        "",
        "Scalar counts are not independent sample sizes. No significance claim is made; repeated inference is not an additional statistical sample.",
        "",
    ]
    lines.extend(f"- {limitation}" for limitation in summary["limitations"])
    return "\n".join(lines) + "\n"
