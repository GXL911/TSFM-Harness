"""Compile explicit CSV study configurations into canonical request plans.

No model is loaded here. Origins, information roles, metric requirements and
the entire execution denominator are fixed before inference.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import fingerprint_json, sha256_bytes
from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.contracts import EvaluationTarget
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.plan import ForecastRequestPlan
from tsfm_lab.protocol.request import build_forecast_request
from tsfm_lab.protocol.window import materialize_window
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.tasks.availability import (
    FeatureAvailabilityRule,
    InformationAvailabilityContract,
)
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _fields(raw, allowed, required, label):
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be an object.")
    unknown, missing = set(raw) - set(allowed), set(required) - set(raw)
    if unknown or missing:
        raise ValueError(f"{label}: unknown={sorted(unknown)}, missing={sorted(missing)}.")


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise ValueError(f"invalid study identifier: {value!r}.")
    return value


def _indexed(values, key, label):
    if not isinstance(values, list) or not values:
        raise ValueError(f"{label} must be a non-empty list.")
    result = {}
    for value in values:
        identifier = _identifier(value[key])
        if identifier in result:
            raise ValueError(f"duplicate {label} identifier: {identifier}.")
        result[identifier] = value
    return result


def _metric(raw):
    if isinstance(raw, str):
        return MetricSpec.from_dict(raw)
    _fields(raw, ("name", "version", "params"), ("name",), "metric")
    return MetricSpec.from_dict(**raw)


def load_source(source, root):
    _fields(
        source,
        (
            "source_id",
            "path",
            "sha256",
            "url",
            "revision",
            "time_column",
            "frequency",
            "series_id_columns",
            "calendar",
        ),
        ("source_id", "path", "time_column", "frequency"),
        "source",
    )
    path = Path(root) / source["path"]
    data = path.read_bytes()
    digest = sha256_bytes(data)
    if source.get("sha256") is not None and source["sha256"] != digest:
        raise ValueError(f"source digest mismatch: {source['source_id']}.")
    # pandas otherwise silently rewrites duplicate CSV header names.
    header = next(csv.reader(data.decode("utf-8-sig").splitlines()))
    if len(header) != len(set(header)):
        raise ValueError("CSV column names must be unique.")
    frame = pd.read_csv(
        path, dtype={name: "string" for name in source.get("series_id_columns", [])}
    )
    for column in source.get("series_id_columns", []):
        if frame[column].isna().any():
            raise ValueError("series identity columns cannot contain missing values.")
    time_column = source["time_column"]
    frame[time_column] = pd.to_datetime(frame[time_column], errors="raise")
    components = source.get("calendar", [])
    if not isinstance(components, list) or len(set(components)) != len(components):
        raise ValueError("calendar must be a list of unique components.")
    for component in components:
        categorical = component.endswith("_one_hot")
        base_component = component.removesuffix("_one_hot")
        if base_component == "hour":
            value, period = frame[time_column].dt.hour, 24
        elif base_component == "weekday":
            value, period = frame[time_column].dt.dayofweek, 7
        else:
            raise ValueError(f"unsupported calendar component: {component}.")
        derived = (
            [
                (f"{base_component}_{index}", (value == index).astype(float))
                for index in range(period)
            ]
            if categorical
            else [
                (f"{base_component}_{suffix}", function(2 * np.pi * value / period))
                for function, suffix in ((np.sin, "sin"), (np.cos, "cos"))
            ]
        )
        for name, values in derived:
            if name in frame:
                raise ValueError(f"calendar derivation would overwrite {name}.")
            frame[name] = values
    return frame, digest, path


@dataclass
class CompiledStudy:
    config: dict
    sources: dict
    cases: dict
    tasks: dict
    targets: dict
    requests: dict
    plans: tuple

    def identity_payload(self):
        return {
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
    _fields(
        config,
        (
            "schema_version",
            "name",
            "description",
            "sources",
            "cases",
            "models",
            "metrics",
            "optional_metrics",
            "comparisons",
            "step_group_size",
            "max_cells",
            "limitations",
            "hypotheses",
        ),
        ("schema_version", "name", "sources", "cases", "models", "metrics", "max_cells"),
        "study config",
    )
    if config["schema_version"] != 1:
        raise ValueError("study config schema_version must be 1.")
    _identifier(config["name"])
    if type(config["max_cells"]) is not int or config["max_cells"] < 1:
        raise ValueError("max_cells must be a positive integer.")
    if type(config.get("step_group_size", 1)) is not int or config.get("step_group_size", 1) < 1:
        raise ValueError("step_group_size must be a positive integer.")
    sources = _indexed(config["sources"], "source_id", "sources")
    raw_cases = _indexed(config["cases"], "case_id", "cases")
    models = _indexed(config["models"], "model_key", "models")
    plan = EvaluationPlan(tuple(_metric(m) for m in config["metrics"]), plan_name=config["name"])
    optional = tuple(_metric(m).fingerprint() for m in config.get("optional_metrics", []))
    frames, provenance = {}, {}
    for key, source in sources.items():
        frame, digest, _ = load_source(source, data_root)
        frames[key] = frame
        provenance[key] = {**source, "sha256": digest, "row_count": len(frame)}
    cases, tasks, targets, requests = {}, {}, {}, {}
    for key, raw in raw_cases.items():
        _fields(
            raw,
            (
                "case_id",
                "source_id",
                "target_columns",
                "past_covariates",
                "future_covariates",
                "static_features",
                "availability",
                "horizon",
                "context_length",
                "quantiles",
                "origins",
                "series_keys",
            ),
            ("case_id", "source_id", "target_columns", "horizon", "context_length", "origins"),
            "case",
        )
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
                {"csv_sha256": source["sha256"], "calendar": source.get("calendar", [])}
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
        origins = raw["origins"]
        if not origins or len(set(origins)) != len(origins) or origins != sorted(origins):
            raise ValueError("origins must be non-empty, sorted and unique.")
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
    plans, route_fingerprints = [], set()
    for key, model in models.items():
        _fields(
            model,
            ("model_key", "model_name", "model_id", "adapter_kwargs", "cases"),
            ("model_key", "model_name"),
            "model",
        )
        selected = model.get("cases", list(cases))
        if not selected or len(set(selected)) != len(selected) or set(selected) - set(cases):
            raise ValueError("model cases must be a non-empty, unique subset of configured cases.")
        route = ModelRoute.from_dict(
            model["model_name"],
            model_id=model.get("model_id"),
            adapter_kwargs=model.get("adapter_kwargs"),
        )
        if route.fingerprint() in route_fingerprints:
            raise ValueError("duplicate model routes would double-count the same system.")
        route_fingerprints.add(route.fingerprint())
        experiment = ExperimentSpec(
            BenchmarkSpec(config["name"], "1", tuple(cases[c] for c in selected)),
            (SystemUnderTestSpec(key, route),),
        )
        plans.append(materialize_experiment_plan(experiment, {}))
    compiled = CompiledStudy(config, provenance, cases, tasks, targets, requests, tuple(plans))
    if sum(len(p.cells) for p in plans) > config["max_cells"]:
        raise ValueError("study exceeds its predeclared max_cells budget.")
    comparison_names = []
    for comparison in config.get("comparisons", []):
        comparison_requests(compiled, comparison)
        comparison_names.append(comparison["name"])
    if len(set(comparison_names)) != len(comparison_names):
        raise ValueError("comparison names must be unique.")
    return compiled
