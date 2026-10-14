"""Compile explicit CSV study configurations into canonical request plans.

No model is loaded here. Origins, information roles, metric requirements and
the entire execution denominator are fixed before inference.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import fingerprint_json
from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.contracts import EvaluationTarget
from tsfm_lab.evaluation.plan import EvaluationPlan
from tsfm_lab.protocol.plan import ForecastRequestPlan
from tsfm_lab.protocol.request import build_forecast_request
from tsfm_lab.protocol.window import materialize_window
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.tasks.availability import (
    FeatureAvailabilityRule,
    InformationAvailabilityContract,
)
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec
from tsfm_lab.study.schema import _fields, _identifier, _metric, validate_config, check_cell_budget
from tsfm_lab.study.source import load_source


@dataclass
class CompiledStudy:
    config: dict
    sources: dict
    cases: dict
    tasks: dict
    targets: dict
    requests: dict
    plans: tuple
    probe_suites: tuple = ()

    def identity_payload(self):
        payload = {
            "config_fingerprint": fingerprint_json(self.config),
            "sources": self.sources,
            "tasks": {key: task.to_dict() for key, task in self.tasks.items()},
            "requests": {
                key: [forecast_request_fingerprint(r) for r in self.requests[key]]
                for key in self.cases
            },
            "targets": {key: target.fingerprint() for key, target in self.targets.items()},
            "plans": [
                {"fingerprint": p.plan_fingerprint, "payload": p.identity_payload()}
                for p in self.plans
            ],
            "expected_cells": sum(len(p.cells) for p in self.plans),
        }
        if self.probe_suites:
            payload["probes"] = [suite.identity_payload() for suite in self.probe_suites]
        return payload


def _pair_key(request):
    return (tuple(request.series_key), request.origin.target_start_index)


def comparison_requests(compiled, comparison):
    _fields(
        comparison,
        ("name", "left", "right", "require_same_history"),
        ("name", "left", "right"),
        "comparison",
    )
    _identifier(comparison["name"])
    sides = []
    for side in ("left", "right"):
        endpoint = comparison[side]
        _fields(endpoint, ("case_id", "model_key"), ("case_id", "model_key"), side)
        case = compiled.cases[endpoint["case_id"]]
        model = next(
            m for m in compiled.config["models"] if m["model_key"] == endpoint["model_key"]
        )
        if model.get("cases") is not None and case.case_id not in model["cases"]:
            raise ValueError("comparison endpoint is outside the model's configured cases.")
        sides.append({_pair_key(r): r for r in compiled.requests[case.case_id]})
    if set(sides[0]) != set(sides[1]):
        raise ValueError("comparisons require the same declared series/origin denominator.")
    for key, left in sides[0].items():
        right = sides[1][key]
        a, b = (
            compiled.tasks[comparison["left"]["case_id"]],
            compiled.tasks[comparison["right"]["case_id"]],
        )
        if (
            a.dataset.dataset_id,
            a.dataset.data_revision,
            a.dataset.target_columns,
            a.horizon,
            left.origin.timestamp,
        ) != (
            b.dataset.dataset_id,
            b.dataset.data_revision,
            b.dataset.target_columns,
            b.horizon,
            right.origin.timestamp,
        ):
            raise ValueError(
                "paired comparisons require identical source, targets and forecast window."
            )
        ta = compiled.targets[forecast_request_fingerprint(left)]
        tb = compiled.targets[forecast_request_fingerprint(right)]
        np.testing.assert_array_equal(ta.values, tb.values)
        if comparison.get("require_same_history", False):
            pd.testing.assert_frame_equal(left.history, right.history)
            pd.testing.assert_frame_equal(left.history_available, right.history_available)
            if left.static_features != right.static_features:
                raise ValueError("paired comparison requires identical static features.")
    return sides


def compile_config(config, data_root):
    sources, raw_cases, routes = validate_config(config)
    plan = EvaluationPlan(tuple(_metric(m) for m in config["metrics"]), plan_name=config["name"])
    optional = tuple(_metric(m).fingerprint() for m in config.get("optional_metrics", []))
    frames, provenance = {}, {}
    for key, source in sources.items():
        frame, digest, _ = load_source(source, data_root)
        frames[key] = frame
        provenance[key] = {**source, "sha256": digest, "row_count": len(frame)}
    cases, tasks, targets, requests = {}, {}, {}, {}
    datasets, keysets, counts = {}, {}, {}
    for key, raw in raw_cases.items():
        source = provenance[raw["source_id"]]
        spec = DatasetSpec(
            dataset_id=source["source_id"],
            target_columns=tuple(raw["target_columns"]),
            past_covariates=tuple(raw.get("past_covariates", ())),
            future_covariates=tuple(raw.get("future_covariates", ())),
            static_features=tuple(raw.get("static_features", ())),
            time_column=source["time_column"],
            frequency=source["frequency"],
            series_id_columns=tuple(source.get("series_id_columns", ())),
            data_revision=fingerprint_json(
                {
                    "csv_sha256": source["sha256"],
                    "calendar": source.get("calendar", []),
                    **({"conversion": source["conversion"]} if "conversion" in source else {}),
                }
            ),
        )
        availability = None
        if "availability" in raw:
            availability = InformationAvailabilityContract(
                tuple(FeatureAvailabilityRule(**r) for r in raw["availability"])
            )
        task = ForecastTaskSpec(
            key,
            spec,
            raw["horizon"],
            tuple(raw.get("quantiles", (0.1, 0.5, 0.9))),
            raw["context_length"],
            availability,
        )
        dataset = ForecastDataset(spec, frames[raw["source_id"]])
        series_keys = tuple(tuple(k) for k in raw.get("series_keys", dataset.series_keys()))
        if not series_keys or len(set(series_keys)) != len(series_keys):
            raise ValueError("series_keys must be non-empty and unique.")
        tasks[key], datasets[key], keysets[key] = task, dataset, series_keys
        counts[key] = len(series_keys) * len(raw["origins"])
    check_cell_budget(config, counts, routes)
    for key, raw in raw_cases.items():
        task, dataset, series_keys = tasks[key], datasets[key], keysets[key]
        spec, origins = task.dataset, raw["origins"]
        compiled = []
        for series_key in series_keys:
            series = dataset.series_frame(series_key)
            times = pd.DatetimeIndex(series[spec.time_column])
            expected = pd.date_range(times[0], periods=len(times), freq=spec.frequency)
            if not times.equals(expected):
                raise ValueError(f"{key}: timestamps must form the declared continuous grid.")
            for index in origins:
                window = materialize_window(
                    dataset,
                    task,
                    ForecastOrigin(index, origin_id=f"origin-{index}"),
                    series_key=series_key,
                )
                request = build_forecast_request(window, task)
                compiled.append(request)
                targets[forecast_request_fingerprint(request)] = EvaluationTarget.from_window(
                    window
                )
        request_plan = ForecastRequestPlan.from_requests(
            protocol_payload={
                "kind": "explicit_origins",
                "origins": origins,
                "series_keys": [list(k) for k in series_keys],
            },
            requests=tuple(compiled),
        )
        cases[key] = BenchmarkCaseSpec.from_request_plan(
            case_id=key,
            request_plan=request_plan,
            evaluation_plan=plan,
            optional_metric_spec_fingerprints=optional,
        )
        tasks[key], requests[key] = task, tuple(compiled)
    plans = []
    for key, (route, selected) in routes.items():
        experiment = ExperimentSpec(
            BenchmarkSpec(config["name"], "1", tuple(cases[c] for c in selected)),
            (SystemUnderTestSpec(key, route),),
        )
        plans.append(materialize_experiment_plan(experiment, {}))
    compiled = CompiledStudy(config, provenance, cases, tasks, targets, requests, tuple(plans))
    for comparison in config.get("comparisons", []):
        comparison_requests(compiled, comparison)
    from tsfm_lab.study.probe_plan import build_probe_suite

    compiled.probe_suites = tuple(build_probe_suite(compiled, p) for p in config.get("probes", []))
    return compiled
