"""Strict study configuration checks, before data/window materialization."""

from __future__ import annotations

import re

from tsfm_lab.evaluation.plan import MetricSpec
from tsfm_lab.runtime.job import ModelRoute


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
        if not isinstance(value, dict) or key not in value:
            raise ValueError(f"{label} entries must be objects containing {key}.")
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


SOURCE_FIELDS = (
    "source_id",
    "path",
    "sha256",
    "url",
    "revision",
    "time_column",
    "frequency",
    "series_id_columns",
    "calendar",
    "conversion",
)
CASE_FIELDS = (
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
)
CASE_REQUIRED = ("case_id", "source_id", "target_columns", "horizon", "context_length", "origins")


def validate_conversion(source):
    conversion = source.get("conversion", {})
    _fields(
        conversion,
        ("encoding", "rename_columns", "timestamp_format", "hour_column", "timezone"),
        (),
        "conversion",
    )
    for key in ("encoding", "timestamp_format", "hour_column", "timezone"):
        if key in conversion and (not isinstance(conversion[key], str) or not conversion[key]):
            raise ValueError(f"conversion {key} must be a non-empty string.")
    renames = conversion.get("rename_columns", {})
    if not isinstance(renames, dict) or any(
        not isinstance(k, str) or not k or not isinstance(v, str) or not v
        for k, v in renames.items()
    ):
        raise ValueError(
            "rename_columns must map non-empty column names to non-empty column names."
        )
    components = source.get("calendar", [])
    if (
        not isinstance(components, list)
        or any(c not in ("hour", "weekday", "hour_one_hot", "weekday_one_hot") for c in components)
        or len(set(components)) != len(components)
    ):
        raise ValueError("calendar must be a list of unique supported components.")
    return conversion


def validate_config(config):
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
            "probes",
            "max_probe_cells",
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
    cases = _indexed(config["cases"], "case_id", "cases")
    models = _indexed(config["models"], "model_key", "models")
    for source in sources.values():
        _fields(source, SOURCE_FIELDS, ("source_id", "path", "time_column", "frequency"), "source")
        validate_conversion(source)
    for case in cases.values():
        _fields(case, CASE_FIELDS, CASE_REQUIRED, "case")
        if case["source_id"] not in sources:
            raise ValueError("case references an unknown source.")
        for key in ("context_length", "horizon"):
            if type(case[key]) is not int or case[key] < 1:
                raise ValueError(f"case {key} must be a positive integer.")
        columns = []
        for key in ("target_columns", "past_covariates", "future_covariates", "static_features"):
            names = case.get(key, [])
            if not isinstance(names, list) or any(not isinstance(n, str) or not n for n in names):
                raise ValueError(f"case {key} must be a list of non-empty column names.")
            columns.extend(names)
        if not case["target_columns"] or len(set(columns)) != len(columns):
            raise ValueError("case requires targets and unique, disjoint variable roles.")
        origins = case["origins"]
        if (
            not isinstance(origins, list)
            or not origins
            or any(type(i) is not int for i in origins)
            or len(set(origins)) != len(origins)
            or origins != sorted(origins)
        ):
            raise ValueError("origins must be non-empty, sorted and unique integers.")
        if "series_keys" in case:
            keys = case["series_keys"]
            if (
                not isinstance(keys, list)
                or not keys
                or any(not isinstance(k, list) for k in keys)
                or len({tuple(k) for k in keys}) != len(keys)
            ):
                raise ValueError("series_keys must be non-empty and unique.")
    routes, fingerprints = {}, set()
    for key, model in models.items():
        _fields(
            model,
            ("model_key", "model_name", "model_id", "adapter_kwargs", "cases"),
            ("model_key", "model_name"),
            "model",
        )
        selected = model.get("cases", list(cases))
        if (
            not isinstance(selected, list)
            or not selected
            or len(set(selected)) != len(selected)
            or set(selected) - set(cases)
        ):
            raise ValueError("model cases must be a non-empty, unique subset of configured cases.")
        route = ModelRoute.from_dict(
            model["model_name"],
            model_id=model.get("model_id"),
            adapter_kwargs=model.get("adapter_kwargs"),
        )
        if route.fingerprint() in fingerprints:
            raise ValueError("duplicate model routes would double-count the same system.")
        fingerprints.add(route.fingerprint())
        routes[key] = (route, selected)
    names = []
    for comparison in config.get("comparisons", []):
        _fields(
            comparison,
            ("name", "left", "right", "require_same_history"),
            ("name", "left", "right"),
            "comparison",
        )
        names.append(_identifier(comparison["name"]))
        for side in ("left", "right"):
            endpoint = comparison[side]
            _fields(endpoint, ("case_id", "model_key"), ("case_id", "model_key"), side)
            if endpoint["model_key"] not in routes or endpoint["case_id"] not in cases:
                raise ValueError("comparison endpoint references an unknown model/case.")
            if endpoint["case_id"] not in routes[endpoint["model_key"]][1]:
                raise ValueError("comparison endpoint is outside the model's configured cases.")
    if len(set(names)) != len(names):
        raise ValueError("comparison names must be unique.")
    # A panel with implicit keys needs source decoding for its exact count.
    # Its one-series lower bound can still reject an impossible budget now.
    minimum = {
        key: len(case["origins"]) * len(case.get("series_keys", [()]))
        for key, case in cases.items()
    }
    check_cell_budget(config, minimum, routes)
    validate_probe_config(config, cases, routes)
    return sources, cases, routes


def check_cell_budget(config, counts, routes):
    cells = sum(counts[case] for _, selected in routes.values() for case in selected)
    if cells > config["max_cells"]:
        raise ValueError("study exceeds its predeclared max_cells budget.")
    return cells


def validate_probe_config(config, cases, routes):
    raw = config.get("probes", [])
    if not isinstance(raw, list):
        raise ValueError("probes must be a list.")
    if raw and (
        type(config.get("max_probe_cells")) is not int or config["max_probe_cells"] < 7 * len(raw)
    ):
        raise ValueError(
            "probes require an explicit max_probe_cells budget covering seven cells per suite."
        )
    names = set()
    for probe in raw:
        fields = (
            "probe_id",
            "case_id",
            "model_key",
            "origin",
            "feature",
            "mask_last_steps",
            "future_shift_steps",
        )
        _fields(probe, (*fields, "check_policy"), fields, "probe")
        # Import only the pure rule catalog, never a backend.
        from tsfm_lab.study.probe_plan import PROBE_CHECK_POLICIES

        if probe.get("check_policy", "strict_v1") not in PROBE_CHECK_POLICIES:
            raise ValueError("unknown probe check_policy.")
        name = _identifier(probe["probe_id"])
        if name in names:
            raise ValueError("probe IDs must be unique.")
        names.add(name)
        if (
            probe["case_id"] not in cases
            or probe["model_key"] not in routes
            or probe["case_id"] not in routes[probe["model_key"]][1]
        ):
            raise ValueError("probe references an unconfigured model/case pair.")
        case = cases[probe["case_id"]]
        if probe["origin"] not in case["origins"] or type(probe["origin"]) is not int:
            raise ValueError("probe origin must belong to its frozen case.")
        if (
            len(case["target_columns"]) != 1
            or not case.get("future_covariates")
            or probe["feature"] not in case.get("past_covariates", [])
        ):
            raise ValueError(
                "information probes require one target, known future inputs and a past feature to mask/promote."
            )
        length, horizon = case["context_length"], case["horizon"]
        if type(probe["mask_last_steps"]) is not int or not 0 < probe["mask_last_steps"] < length:
            raise ValueError("probe mask_last_steps must lie inside the history length.")
        if (
            type(probe["future_shift_steps"]) is not int
            or not 0 < probe["future_shift_steps"] < horizon
        ):
            raise ValueError("probe future_shift_steps must lie inside the horizon.")
