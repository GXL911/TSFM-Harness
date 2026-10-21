"""Read-only explanations of compiled plans and independently verified results.

These views are conveniences, never another source of request/scoring identity.
They do not add files to a prepared or completed study.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import pandas as pd

from tsfm_lab.adapters.capabilities import (
    FrequencyRequirement,
    configured_frequency_incompatibilities,
)
from tsfm_lab.core.registry import get_forecaster_capabilities
from tsfm_lab.evaluation.contracts import build_evaluation_request
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study.artifacts import cell_path, read_json, run_id_for
from tsfm_lab.study.config import compile_config
from tsfm_lab.study.frozen import load_frozen
from tsfm_lab.study.replay import verify_study


def _times(request, source):
    # Request frame indexes are source row labels, not necessarily timestamps.
    # The compiler has already checked the declared continuous time grid.
    start = pd.Timestamp(request.origin.timestamp)
    timezone = source.get("conversion", {}).get("timezone")
    if timezone is not None:
        start = start.tz_convert(timezone)
    offset = pd.tseries.frequencies.to_offset(request.frequency)
    history = pd.date_range(end=start, periods=len(request.history) + 1, freq=offset)[:-1]
    future = pd.date_range(start=start, periods=request.horizon, freq=offset)
    return history, future


def describe_plan(compiled):
    """Explain exact windows and declared route support, without backend loading.

    Unsupported pairs remain in the frozen denominator: execution records their
    failures. Preflight is not checkpoint, environment or adapter-kwargs validation.
    """
    cases = []
    for key, task in compiled.tasks.items():
        windows = []
        for request in compiled.requests[key]:
            index = request.origin.target_start_index
            history_times, future_times = _times(request, compiled.sources[task.dataset.dataset_id])
            windows.append(
                {
                    "series_key": list(request.series_key),
                    "origin_index": index,
                    "history_rows": [index - len(request.history), index],
                    "forecast_rows": [index, index + request.horizon],
                    "history_timestamps": [str(history_times[0]), str(history_times[-1])],
                    "forecast_timestamps": [str(future_times[0]), str(future_times[-1])],
                    "unavailable_history_cells": {
                        name: int((~request.history_available[name]).sum())
                        for name in request.history.columns
                    },
                }
            )
        cases.append(
            {
                "case_id": key,
                "source_id": task.dataset.dataset_id,
                "targets": list(task.dataset.target_columns),
                "past_covariates": list(task.dataset.past_covariates),
                "future_covariates": list(task.dataset.future_covariates),
                "static_features": list(task.dataset.static_features),
                "availability": [
                    {**asdict(rule), "kind": rule.kind.value} for rule in task.availability.rules
                ],
                "frequency": task.dataset.frequency,
                "quantiles": list(task.quantiles),
                "context_length": task.context_length,
                "horizon": task.horizon,
                "windows": windows,
            }
        )
    matches = []
    for plan in compiled.plans:
        sut = plan.experiment.suts[0]
        route = sut.model_route
        for case in plan.experiment.benchmark.cases:
            rejections = []
            for request in compiled.requests[case.case_id]:
                try:
                    caps = get_forecaster_capabilities(route.model_name)
                    reasons = caps.incompatibilities(request)
                    if caps.frequency_requirement is FrequencyRequirement.ADAPTER_CONFIG_REQUIRED:
                        reasons += configured_frequency_incompatibilities(
                            request=request,
                            configured_frequency=route.to_dict()["adapter_kwargs"].get("freq"),
                            model_name=route.model_name,
                        )
                except (ValueError, KeyError) as exc:
                    reasons = (str(exc),)
                if reasons:
                    rejections.append(
                        {
                            "series_key": list(request.series_key),
                            "origin_index": request.origin.target_start_index,
                            "reasons": list(reasons),
                        }
                    )
            count = len(compiled.requests[case.case_id])
            matches.append(
                {
                    "model_key": sut.sut_id,
                    "route": route.to_dict(),
                    "case_id": case.case_id,
                    "expected_cells": count,
                    "compatible_cells": count - len(rejections),
                    "rejected_cells": len(rejections),
                    "rejections": rejections,
                }
            )
    return {
        "name": compiled.config["name"],
        "expected_cells": sum(len(p.cells) for p in compiled.plans),
        "expected_probe_cells": sum(len(s.cases) for s in compiled.probe_suites),
        "row_intervals": "zero-based, half-open [start, stop); timestamps include both endpoints",
        "sources": compiled.sources,
        "cases": cases,
        "model_matches": matches,
        "metrics": compiled.config["metrics"],
        "optional_metrics": compiled.config.get("optional_metrics", []),
        "comparisons": compiled.config.get("comparisons", []),
        "probe_suites": [
            {
                "probe_id": suite.probe_id,
                "check_policy": suite.check_policy,
                "route": suite.route.to_dict(),
                "expected_cells": len(suite.cases),
                "rules": suite.identity_payload().get("rules", "historical strict_v1 rules"),
            }
            for suite in compiled.probe_suites
        ],
        "scope": "declared request compatibility only; no checkpoint execution or environment validation",
        "rejections": "retained in the denominator; never silently dropped",
    }


def explain_config(config, *, data_root=None):
    path = None if isinstance(config, dict) else Path(config)
    raw = config if path is None else read_json(path)
    root = Path(data_root) if data_root is not None else (path.parent if path else Path.cwd())
    return describe_plan(compile_config(raw, root))


def inspect_study(output, *, verify_source=False):
    """Verify first, then expose predictions and failures without mutating evidence."""
    output = Path(output).resolve()
    summary = verify_study(output, verify_source=verify_source)
    frozen, compiled = load_frozen(output)
    runtime = FileRunStore(output / "runtime")
    cells = []
    for plan in compiled.plans:
        run_id = run_id_for(plan)
        for cell in plan.cells:
            row = read_json(cell_path(output, cell))
            request = runtime.load_request(run_id, cell.expected_job_id)
            entry = {
                **row,
                "series_key": list(request.series_key),
                "origin_index": request.origin.target_start_index,
                "cell_file": str(cell_path(output, cell).resolve()),
                "forecast": None,
            }
            if row["status"] != "execution_failed":
                target = compiled.targets[cell.request_fingerprint]
                evaluation = build_evaluation_request(runtime, run_id, cell.expected_job_id, target)
                forecast = evaluation.forecast
                entry["forecast"] = {
                    "timestamps": [
                        str(t)
                        for t in _times(
                            request,
                            compiled.sources[
                                compiled.tasks[cell.benchmark_case_id].dataset.dataset_id
                            ],
                        )[1]
                    ],
                    "feature_names": forecast.feature_names,
                    "point": forecast.point.tolist(),
                    "point_kind": forecast.point_kind.value,
                    "quantile_levels": list(forecast.quantile_levels),
                    "quantiles": forecast.quantiles.tolist(),
                    "truth": target.values.tolist(),
                    "artifact_sha256": evaluation.forecast_artifact_sha256,
                }
            cells.append(entry)
    return {
        "verified": True,
        "frozen_fingerprint": frozen["fingerprint"],
        "study": str(output),
        "report": str(output / "report.md"),
        "status_counts": summary["status_counts"],
        "expected_cells": summary["expected_cells"],
        "failures": summary["failures"],
        "metric_completeness": summary["metric_completeness"],
        "mechanism_probes": summary.get("mechanism_probes", []),
        "cells": cells,
        "files": {
            name: str(output / name)
            for name in (
                "report.json",
                "frozen.json",
                "run.json",
                "manifest.json",
                "cells",
                "runtime",
                "evaluation",
                "benchmark",
                "experiments",
                "probes",
            )
            if (output / name).exists()
        },
    }


def render_plan(plan):
    lines = [
        f"Study: {plan['name']}",
        f"Planned: {plan['expected_cells']} scored cells + {plan['expected_probe_cells']} probe cells",
        plan["row_intervals"],
    ]
    for case in plan["cases"]:
        lines.extend(
            [
                f"Case {case['case_id']}: targets={case['targets']}, L={case['context_length']}, H={case['horizon']}, frequency={case['frequency']}",
                f"  Information: past={case['past_covariates']}; future={case['future_covariates']}; static={case['static_features']}; quantiles={case['quantiles']}",
            ]
        )
        lines.append(f"  Availability rules: {case['availability']}")
        for window in case["windows"]:
            lines.append(
                f"  series={window['series_key']} origin={window['origin_index']}: "
                f"history {window['history_rows']} {window['history_timestamps']}; "
                f"predict {window['forecast_rows']} {window['forecast_timestamps']}; "
                f"unavailable={window['unavailable_history_cells']}"
            )
    for match in plan["model_matches"]:
        lines.append(
            f"Match {match['model_key']} ({match['route']['model_name']}) / {match['case_id']}: "
            f"{match['compatible_cells']} compatible, {match['rejected_cells']} rejected / {match['expected_cells']} planned"
        )
        for rejection in match["rejections"]:
            lines.append(
                f"  origin={rejection['origin_index']} series={rejection['series_key']}: "
                + "; ".join(rejection["reasons"])
            )
    lines.extend(
        [
            f"Metrics: {plan['metrics']}; optional={plan['optional_metrics']}",
            plan["scope"],
            plan["rejections"],
        ]
    )
    for suite in plan["probe_suites"]:
        lines.append(
            f"Probe {suite['probe_id']}: {suite['expected_cells']} separate cells; "
            f"policy={suite['check_policy']}; rules={suite['rules']}"
        )
    return "\n".join(lines)


def render_results(view):
    lines = [
        f"Verified study: {view['study']}",
        f"Report: {view['report']}",
        f"Cells: {view['status_counts']} / {view['expected_cells']} planned",
    ]
    for cell in view["cells"]:
        lines.append(
            f"{cell['case_id']} / {cell['model_key']} origin={cell['origin_index']} "
            f"series={cell['series_key']}: {cell['status']}"
        )
        if cell["forecast"] is not None:
            lines.append(f"  point={cell['forecast']['point']}; truth={cell['forecast']['truth']}")
        if cell.get("error"):
            lines.append(f"  {cell['error_type']}: {cell['error']}")
        lines.append(f"  cell: {cell['cell_file']}")
    lines.append("Internal files: " + str(view["files"]))
    lines.append("Metric completeness and probe checks: use --format json for full records.")
    return "\n".join(lines)
