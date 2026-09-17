from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from tsfm_lab.benchmark.control import BenchmarkCaseSpec
from tsfm_lab.bridges.contracts import (
    BridgeCompatibilityError,
    BridgeProvenance,
    BridgedBenchmarkCase,
)
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _nonempty_string(value: Any, *, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BridgeCompatibilityError(f"FEV {label} must be a non-empty string.")
    return value.strip()


def _optional_string(value: Any, *, label: str) -> str | None:
    if value is None:
        return None
    return _nonempty_string(value, label=label)


def _positive_int(value: Any, *, label: str) -> int:
    if type(value) is not int or value < 1:
        raise BridgeCompatibilityError(f"FEV {label} must be a positive integer.")
    return value


def _name_tuple(value: Any, *, label: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    if value is None:
        return default
    if isinstance(value, str):
        values = (value,)
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        values = tuple(value)
    else:
        raise BridgeCompatibilityError(f"FEV {label} must be a string or sequence of strings.")
    normalized = tuple(_nonempty_string(item, label=label) for item in values)
    if len(set(normalized)) != len(normalized):
        raise BridgeCompatibilityError(f"FEV {label} must not contain duplicates.")
    return normalized


def _target_columns(raw: Mapping[str, Any]) -> tuple[str, ...]:
    if "target" in raw:
        return _name_tuple(raw["target"], label="target")
    if "target_columns" in raw:
        return _name_tuple(raw["target_columns"], label="target_columns")
    if "target_column" in raw:
        return _name_tuple(raw["target_column"], label="target_column")
    return ("target",)


def _metric_name_and_params(config: Any) -> tuple[str, dict[str, Any]]:
    if isinstance(config, str):
        return config.strip().upper(), {}
    if isinstance(config, Mapping):
        if "name" not in config:
            raise BridgeCompatibilityError("FEV metric dictionaries must contain a 'name' field.")
        name = _nonempty_string(config["name"], label="metric name").upper()
        return name, {str(key): value for key, value in config.items() if key != "name"}
    raise BridgeCompatibilityError("FEV metric configuration must be a string or mapping.")


def _map_metric(config: Any, *, seasonality: int, has_quantiles: bool) -> MetricSpec:
    name, params = _metric_name_and_params(config)
    if name == "MAE":
        if params:
            raise BridgeCompatibilityError("FEV MAE parameters are not supported by the exact bridge.")
        return MetricSpec.from_dict("mae")
    if name == "RMSE":
        if params:
            raise BridgeCompatibilityError("FEV RMSE parameters are not supported by the exact bridge.")
        return MetricSpec.from_dict("rmse")
    if name == "MASE":
        unsupported = set(params) - {"epsilon"}
        if unsupported:
            raise BridgeCompatibilityError(
                f"FEV MASE parameters are not representable exactly: {sorted(unsupported)}."
            )
        epsilon = float(params.get("epsilon", 0.0))
        if epsilon != 0.0:
            raise BridgeCompatibilityError(
                "FEV MASE epsilon != 0 changes metric semantics and is not supported."
            )
        return MetricSpec.from_dict("mase", params={"seasonality": seasonality})
    if name == "WQL":
        unsupported = set(params) - {"epsilon"}
        if unsupported:
            raise BridgeCompatibilityError(
                f"FEV WQL parameters are not representable exactly: {sorted(unsupported)}."
            )
        epsilon = float(params.get("epsilon", 0.0))
        if epsilon != 0.0:
            raise BridgeCompatibilityError(
                "FEV WQL epsilon != 0 changes metric semantics and is not supported."
            )
        if not has_quantiles:
            raise BridgeCompatibilityError("FEV WQL requires non-empty quantile_levels.")
        return MetricSpec.from_dict("mean_weighted_quantile_loss")
    raise BridgeCompatibilityError(
        f"FEV metric {name!r} has no proven exact internal mapping in V0.14."
    )


def _context_length(raw: Mapping[str, Any]) -> int | None:
    minimum = _positive_int(raw.get("min_context_length", 1), label="min_context_length")
    maximum_raw = raw.get("max_context_length")
    if maximum_raw is None:
        if minimum != 1:
            raise BridgeCompatibilityError(
                "FEV min_context_length > 1 with unbounded max_context_length is not "
                "representable by the current single context-length contract."
            )
        return None
    maximum = _positive_int(maximum_raw, label="max_context_length")
    if maximum < minimum:
        raise BridgeCompatibilityError("FEV max_context_length must be >= min_context_length.")
    if minimum != maximum:
        raise BridgeCompatibilityError(
            "FEV min/max context range is not representable exactly; V0.14 supports "
            "only the default unbounded context or min_context_length == max_context_length."
        )
    return maximum


def _rolling_protocol(raw: Mapping[str, Any], *, horizon: int, num_windows: int) -> RollingOriginProtocol:
    step_raw = raw.get("window_step_size")
    step = horizon if step_raw is None else step_raw
    if type(step) is not int or step < 1:
        raise BridgeCompatibilityError(
            "FEV string/timedelta window_step_size is not representable by the current index-based protocol."
        )

    cutoff = raw.get("initial_cutoff")
    default_relative_cutoff = -horizon - (num_windows - 1) * step
    if cutoff is None or cutoff == default_relative_cutoff:
        return RollingOriginProtocol(stride=step, num_origins=num_windows)
    if type(cutoff) is int and cutoff >= 1:
        return RollingOriginProtocol(
            stride=step,
            first_target_start_index=cutoff,
            num_origins=num_windows,
        )
    if isinstance(cutoff, str):
        raise BridgeCompatibilityError(
            "FEV timestamp-string initial_cutoff is not representable by the current index-based protocol."
        )
    raise BridgeCompatibilityError(
        "FEV non-default negative initial_cutoff is relative to each series and cannot be "
        "represented exactly by the current absolute-index protocol."
    )


def bridge_fev_task(raw: Mapping[str, Any]) -> BridgedBenchmarkCase:
    """Translate one representable FEV task/evaluation-summary mapping into the canon."""

    if not isinstance(raw, Mapping):
        raise TypeError("raw must be a mapping containing FEV task metadata.")

    dataset_path = _nonempty_string(raw.get("dataset_path"), label="dataset_path")
    dataset_config = _optional_string(raw.get("dataset_config"), label="dataset_config")
    dataset_fingerprint = _nonempty_string(
        raw.get("dataset_fingerprint"), label="dataset_fingerprint"
    )
    horizon = _positive_int(raw.get("horizon"), label="horizon")
    num_windows = _positive_int(raw.get("num_windows", 1), label="num_windows")
    seasonality = _positive_int(raw.get("seasonality", 1), label="seasonality")

    generated_targets = raw.get("generate_univariate_targets_from")
    if generated_targets not in (None, [], ()):
        raise BridgeCompatibilityError(
            "FEV generate_univariate_targets_from changes dataset representation and is "
            "not supported by the definition-only V0.14 bridge."
        )

    quantile_raw = raw.get("quantile_levels")
    quantiles = () if quantile_raw is None else tuple(float(value) for value in quantile_raw)
    if not quantiles:
        raise BridgeCompatibilityError(
            "FEV point-only tasks cannot be represented exactly because the current "
            "ForecastTaskSpec/ForecastRequest contract requires non-empty quantiles."
        )
    if tuple(sorted(set(quantiles))) != quantiles or any(
        not 0.0 < value < 1.0 for value in quantiles
    ):
        raise BridgeCompatibilityError("FEV quantile_levels must be sorted, unique, and inside (0, 1).")

    targets = _target_columns(raw)
    past_dynamic = _name_tuple(raw.get("past_dynamic_columns"), label="past_dynamic_columns")
    known_dynamic = _name_tuple(raw.get("known_dynamic_columns"), label="known_dynamic_columns")
    static_columns = _name_tuple(raw.get("static_columns"), label="static_columns")
    id_column = _nonempty_string(raw.get("id_column", "id"), label="id_column")
    timestamp_column = _nonempty_string(
        raw.get("timestamp_column", "timestamp"), label="timestamp_column"
    )
    frequency = _optional_string(raw.get("frequency", raw.get("freq")), label="frequency")

    context_length = _context_length(raw)
    protocol = _rolling_protocol(raw, horizon=horizon, num_windows=num_windows)

    metric_configs: list[Any] = [raw.get("eval_metric", "MASE")]
    extra_metrics = raw.get("extra_metrics", ())
    if extra_metrics is None:
        extra_metrics = ()
    if not isinstance(extra_metrics, Sequence) or isinstance(extra_metrics, (str, bytes)):
        raise BridgeCompatibilityError("FEV extra_metrics must be a sequence.")
    metric_configs.extend(extra_metrics)
    metric_specs = tuple(
        _map_metric(config, seasonality=seasonality, has_quantiles=bool(quantiles))
        for config in metric_configs
    )
    try:
        evaluation_plan = EvaluationPlan(metrics=metric_specs, plan_name="fev-exact")
    except ValueError as exc:
        raise BridgeCompatibilityError(
            "FEV task contains duplicate or incompatible metric specifications."
        ) from exc

    dataset_identity = f"{dataset_path}:{dataset_config or 'default'}"
    dataset = DatasetSpec(
        dataset_id=f"fev:{dataset_identity}",
        target_columns=targets,
        past_covariates=past_dynamic,
        future_covariates=known_dynamic,
        static_features=static_columns,
        frequency=frequency,
        time_column=timestamp_column,
        series_id_columns=(id_column,),
        data_revision=f"fev:{dataset_fingerprint}",
    )
    task_name = _optional_string(raw.get("task_name"), label="task_name")
    external_id = task_name or dataset_config or dataset_path
    task = ForecastTaskSpec(
        task_id=f"fev:{external_id}",
        dataset=dataset,
        horizon=horizon,
        quantiles=quantiles,
        context_length=context_length,
    )
    case = BenchmarkCaseSpec(
        case_id=f"fev:{external_id}",
        task=task,
        protocol=protocol,
        evaluation_plan=evaluation_plan,
        tags=("external:fev",),
    )

    provenance_payload = {
        "dataset_path": dataset_path,
        "dataset_config": dataset_config,
        "dataset_fingerprint": dataset_fingerprint,
        "horizon": horizon,
        "num_windows": num_windows,
        "initial_cutoff": raw.get("initial_cutoff"),
        "window_step_size": raw.get("window_step_size"),
        "min_context_length": raw.get("min_context_length", 1),
        "max_context_length": raw.get("max_context_length"),
        "seasonality": seasonality,
        "eval_metric": raw.get("eval_metric", "MASE"),
        "extra_metrics": list(extra_metrics),
        "quantile_levels": list(quantiles),
        "id_column": id_column,
        "timestamp_column": timestamp_column,
        "target_columns": list(targets),
        "known_dynamic_columns": list(known_dynamic),
        "past_dynamic_columns": list(past_dynamic),
        "static_columns": list(static_columns),
        "frequency": frequency,
    }
    provenance = BridgeProvenance.from_payload(
        source="fev",
        source_version=_optional_string(raw.get("fev_version"), label="fev_version"),
        external_id=external_id,
        payload=provenance_payload,
    )
    return BridgedBenchmarkCase(case=case, provenance=provenance)
