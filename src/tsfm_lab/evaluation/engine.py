from __future__ import annotations

from collections.abc import Callable

import numpy as np

from tsfm_lab.evaluation.contracts import EvaluationRequest
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec, default_evaluation_plan
from tsfm_lab.evaluation.records import (
    MetricFamily,
    MetricRecord,
    MetricStatus,
    ReductionKind,
    finalize_reduction,
)


def _identity_kwargs(request: EvaluationRequest, spec: MetricSpec) -> dict[str, object]:
    return {
        "run_id": request.run_id,
        "job_id": request.job_id,
        "task_fingerprint": request.task_fingerprint,
        "request_fingerprint": request.request_fingerprint,
        "model_route_fingerprint": request.model_route_fingerprint,
        "runtime_policy_fingerprint": request.runtime_policy_fingerprint,
        "target_fingerprint": request.target_fingerprint,
        "forecast_artifact_sha256": request.forecast_artifact_sha256,
        "series_key": request.series_key,
        "origin": request.origin,
        "metric_name": spec.name,
        "metric_version": spec.version,
        "metric_spec_fingerprint": spec.fingerprint(),
    }


def _record(
    request: EvaluationRequest,
    spec: MetricSpec,
    *,
    family: MetricFamily,
    numerator: float,
    normalizer: float,
    sample_count: int,
    reduction: ReductionKind,
    dimensions: dict[str, object] | None = None,
) -> MetricRecord:
    value = finalize_reduction(
        reduction,
        numerator=float(numerator),
        normalizer=float(normalizer),
    )
    return MetricRecord(
        **_identity_kwargs(request, spec),
        family=family,
        value=value,
        numerator=float(numerator),
        normalizer=float(normalizer),
        sample_count=sample_count,
        reduction=reduction,
        status=MetricStatus.COMPUTED,
        dimensions=dimensions or {},
    )


def _not_applicable(
    request: EvaluationRequest,
    spec: MetricSpec,
    *,
    family: MetricFamily,
    reason: str,
    dimensions: dict[str, object] | None = None,
) -> MetricRecord:
    return MetricRecord(
        **_identity_kwargs(request, spec),
        family=family,
        value=None,
        numerator=None,
        normalizer=None,
        sample_count=0,
        reduction=ReductionKind.NONE,
        status=MetricStatus.NOT_APPLICABLE,
        reason=reason,
        dimensions=dimensions or {},
    )


def _require_no_params(spec: MetricSpec) -> None:
    if spec.params:
        raise ValueError(f"metric {spec.name!r} does not accept parameters.")


def _feature_dimensions(request: EvaluationRequest) -> dict[str, object]:
    return {"feature_names": list(request.target.feature_names)}


def _quantile_levels(request: EvaluationRequest) -> tuple[float, ...]:
    return tuple(float(value) for value in request.forecast.quantile_levels)


def _quantile_losses(request: EvaluationRequest) -> np.ndarray | None:
    levels = _quantile_levels(request)
    if not levels:
        return None
    y_true = request.target.values.astype(np.float64, copy=False)
    quantiles = request.forecast.quantiles.astype(np.float64, copy=False)
    losses = []
    for index, quantile in enumerate(levels):
        diff = y_true - quantiles[index]
        losses.append(np.maximum(quantile * diff, (quantile - 1.0) * diff))
    return np.stack(losses, axis=0)


def _find_quantile(levels: tuple[float, ...], requested: float) -> int | None:
    matches = [
        index
        for index, level in enumerate(levels)
        if np.isclose(level, requested, rtol=0.0, atol=1e-12)
    ]
    if len(matches) > 1:
        raise ValueError("forecast contains duplicate near-equal quantile levels.")
    return matches[0] if matches else None


def _evaluate_mae(request: EvaluationRequest, spec: MetricSpec) -> MetricRecord:
    _require_no_params(spec)
    error = np.abs(
        request.target.values.astype(np.float64, copy=False)
        - request.forecast.point.astype(np.float64, copy=False)
    )
    return _record(
        request,
        spec,
        family=MetricFamily.POINT_ACCURACY,
        numerator=float(np.sum(error)),
        normalizer=float(error.size),
        sample_count=int(error.size),
        reduction=ReductionKind.MEAN,
        dimensions=_feature_dimensions(request),
    )


def _evaluate_rmse(request: EvaluationRequest, spec: MetricSpec) -> MetricRecord:
    _require_no_params(spec)
    error = (
        request.target.values.astype(np.float64, copy=False)
        - request.forecast.point.astype(np.float64, copy=False)
    )
    squared = error**2
    return _record(
        request,
        spec,
        family=MetricFamily.POINT_ACCURACY,
        numerator=float(np.sum(squared)),
        normalizer=float(squared.size),
        sample_count=int(squared.size),
        reduction=ReductionKind.ROOT_MEAN,
        dimensions=_feature_dimensions(request),
    )


def _evaluate_mean_pinball(
    request: EvaluationRequest,
    spec: MetricSpec,
) -> MetricRecord:
    _require_no_params(spec)
    levels = _quantile_levels(request)
    dimensions = {
        **_feature_dimensions(request),
        "quantile_levels": list(levels),
    }
    losses = _quantile_losses(request)
    if losses is None:
        return _not_applicable(
            request,
            spec,
            family=MetricFamily.PROBABILISTIC_ACCURACY,
            reason="forecast artifact contains no quantile forecasts.",
            dimensions=dimensions,
        )
    return _record(
        request,
        spec,
        family=MetricFamily.PROBABILISTIC_ACCURACY,
        numerator=float(np.sum(losses)),
        normalizer=float(losses.size),
        sample_count=int(losses.size),
        reduction=ReductionKind.MEAN,
        dimensions=dimensions,
    )


def _evaluate_mean_wql(request: EvaluationRequest, spec: MetricSpec) -> MetricRecord:
    _require_no_params(spec)
    levels = _quantile_levels(request)
    dimensions = {
        **_feature_dimensions(request),
        "quantile_levels": list(levels),
        "definition": "2*sum_pinball/(Q*sum_abs_target)",
    }
    losses = _quantile_losses(request)
    if losses is None:
        return _not_applicable(
            request,
            spec,
            family=MetricFamily.PROBABILISTIC_ACCURACY,
            reason="forecast artifact contains no quantile forecasts.",
            dimensions=dimensions,
        )
    target_abs_sum = float(
        np.sum(np.abs(request.target.values.astype(np.float64, copy=False)))
    )
    normalizer = float(len(levels)) * target_abs_sum
    if normalizer <= 0.0:
        return _not_applicable(
            request,
            spec,
            family=MetricFamily.PROBABILISTIC_ACCURACY,
            reason="mean weighted quantile loss is undefined when absolute target sum is zero.",
            dimensions=dimensions,
        )
    return _record(
        request,
        spec,
        family=MetricFamily.PROBABILISTIC_ACCURACY,
        numerator=2.0 * float(np.sum(losses)),
        normalizer=normalizer,
        sample_count=int(losses.size),
        reduction=ReductionKind.RATIO,
        dimensions=dimensions,
    )


def _interval_params(spec: MetricSpec) -> tuple[float, float]:
    params = spec.params
    if set(params) != {"lower_quantile", "upper_quantile"}:
        raise ValueError(
            f"metric {spec.name!r} requires lower_quantile and upper_quantile parameters."
        )
    lower = float(params["lower_quantile"])
    upper = float(params["upper_quantile"])
    if not 0.0 < lower < upper < 1.0:
        raise ValueError("interval quantiles must satisfy 0 < lower < upper < 1.")
    return lower, upper


def _interval_data(
    request: EvaluationRequest,
    spec: MetricSpec,
) -> tuple[np.ndarray, np.ndarray, dict[str, object]] | MetricRecord:
    lower_level, upper_level = _interval_params(spec)
    levels = _quantile_levels(request)
    dimensions = {
        **_feature_dimensions(request),
        "lower_quantile": lower_level,
        "upper_quantile": upper_level,
        "nominal_coverage": upper_level - lower_level,
    }
    lower_index = _find_quantile(levels, lower_level)
    upper_index = _find_quantile(levels, upper_level)
    missing = []
    if lower_index is None:
        missing.append(str(lower_level))
    if upper_index is None:
        missing.append(str(upper_level))
    if missing:
        return _not_applicable(
            request,
            spec,
            family=MetricFamily.CALIBRATION,
            reason="required interval quantiles are unavailable: " + ", ".join(missing) + ".",
            dimensions=dimensions,
        )
    quantiles = request.forecast.quantiles.astype(np.float64, copy=False)
    return quantiles[lower_index], quantiles[upper_index], dimensions


def _evaluate_interval_coverage(
    request: EvaluationRequest,
    spec: MetricSpec,
) -> MetricRecord:
    interval = _interval_data(request, spec)
    if isinstance(interval, MetricRecord):
        return interval
    lower, upper, dimensions = interval
    y_true = request.target.values.astype(np.float64, copy=False)
    inside = (y_true >= lower) & (y_true <= upper)
    return _record(
        request,
        spec,
        family=MetricFamily.CALIBRATION,
        numerator=float(np.count_nonzero(inside)),
        normalizer=float(inside.size),
        sample_count=int(inside.size),
        reduction=ReductionKind.MEAN,
        dimensions=dimensions,
    )


def _evaluate_interval_width(
    request: EvaluationRequest,
    spec: MetricSpec,
) -> MetricRecord:
    interval = _interval_data(request, spec)
    if isinstance(interval, MetricRecord):
        return interval
    lower, upper, dimensions = interval
    widths = upper - lower
    return _record(
        request,
        spec,
        family=MetricFamily.CALIBRATION,
        numerator=float(np.sum(widths)),
        normalizer=float(widths.size),
        sample_count=int(widths.size),
        reduction=ReductionKind.MEAN,
        dimensions=dimensions,
    )


def _evaluate_quantile_crossing(
    request: EvaluationRequest,
    spec: MetricSpec,
) -> MetricRecord:
    _require_no_params(spec)
    levels = _quantile_levels(request)
    dimensions = {
        **_feature_dimensions(request),
        "quantile_levels": list(levels),
        "comparison": "adjacent_quantiles",
    }
    if len(levels) < 2:
        return _not_applicable(
            request,
            spec,
            family=MetricFamily.CALIBRATION,
            reason="quantile crossing rate requires at least two quantile levels.",
            dimensions=dimensions,
        )
    quantiles = request.forecast.quantiles.astype(np.float64, copy=False)
    crossings = quantiles[:-1] > quantiles[1:]
    return _record(
        request,
        spec,
        family=MetricFamily.CALIBRATION,
        numerator=float(np.count_nonzero(crossings)),
        normalizer=float(crossings.size),
        sample_count=int(crossings.size),
        reduction=ReductionKind.MEAN,
        dimensions=dimensions,
    )


def _evaluate_mase(request: EvaluationRequest, spec: MetricSpec) -> MetricRecord:
    params = spec.params
    if set(params) != {"seasonality"}:
        raise ValueError("mase requires exactly one parameter: seasonality.")
    seasonality = params["seasonality"]
    if type(seasonality) is not int or seasonality < 1:
        raise ValueError("mase seasonality must be a positive integer.")

    dimensions = {
        **_feature_dimensions(request),
        "seasonality": seasonality,
        "scale_method": "mean_absolute_seasonal_difference",
    }
    target_columns = list(request.forecast_request.target_columns)
    history = request.forecast_request.history.loc[:, target_columns].to_numpy(
        dtype=np.float64,
        copy=False,
    )
    available = request.forecast_request.history_available.loc[:, target_columns].to_numpy(
        dtype=bool,
        copy=False,
    )
    if history.shape[0] <= seasonality:
        return _not_applicable(
            request,
            spec,
            family=MetricFamily.POINT_ACCURACY,
            reason=(
                "mase requires more history rows than the configured seasonality "
                f"({seasonality})."
            ),
            dimensions=dimensions,
        )

    scales: list[float] = []
    for feature_index, feature_name in enumerate(target_columns):
        current = history[seasonality:, feature_index]
        lagged = history[:-seasonality, feature_index]
        valid = (
            available[seasonality:, feature_index]
            & available[:-seasonality, feature_index]
            & np.isfinite(current)
            & np.isfinite(lagged)
        )
        if not np.any(valid):
            return _not_applicable(
                request,
                spec,
                family=MetricFamily.POINT_ACCURACY,
                reason=(
                    "mase has no valid seasonal history pairs for target feature "
                    f"{feature_name!r}."
                ),
                dimensions=dimensions,
            )
        scale = float(np.mean(np.abs(current[valid] - lagged[valid])))
        if not np.isfinite(scale) or scale <= 0.0:
            return _not_applicable(
                request,
                spec,
                family=MetricFamily.POINT_ACCURACY,
                reason=(
                    "mase seasonal scale is zero or invalid for target feature "
                    f"{feature_name!r}."
                ),
                dimensions=dimensions,
            )
        scales.append(scale)

    y_true = request.target.values.astype(np.float64, copy=False)
    point = request.forecast.point.astype(np.float64, copy=False)
    scaled_absolute_error = np.abs(y_true - point) / np.asarray(scales)[None, :]
    return _record(
        request,
        spec,
        family=MetricFamily.POINT_ACCURACY,
        numerator=float(np.sum(scaled_absolute_error)),
        normalizer=float(scaled_absolute_error.size),
        sample_count=int(scaled_absolute_error.size),
        reduction=ReductionKind.MEAN,
        dimensions=dimensions,
    )


_METRIC_EVALUATORS: dict[str, Callable[[EvaluationRequest, MetricSpec], MetricRecord]] = {
    "mae": _evaluate_mae,
    "rmse": _evaluate_rmse,
    "mean_pinball_loss": _evaluate_mean_pinball,
    "mean_weighted_quantile_loss": _evaluate_mean_wql,
    "interval_coverage": _evaluate_interval_coverage,
    "interval_width": _evaluate_interval_width,
    "quantile_crossing_rate": _evaluate_quantile_crossing,
    "mase": _evaluate_mase,
}


def evaluate_request(
    request: EvaluationRequest,
    plan: EvaluationPlan | None = None,
) -> tuple[MetricRecord, ...]:
    """Evaluate one committed forecast under an explicit, fingerprinted plan."""

    if not isinstance(request, EvaluationRequest):
        raise TypeError("request must be an EvaluationRequest.")
    selected_plan = plan or default_evaluation_plan()
    if not isinstance(selected_plan, EvaluationPlan):
        raise TypeError("plan must be an EvaluationPlan or None.")

    records: list[MetricRecord] = []
    for spec in selected_plan.metrics:
        evaluator = _METRIC_EVALUATORS.get(spec.name)
        if evaluator is None:
            raise ValueError(f"unsupported built-in metric: {spec.name!r}.")
        records.append(evaluator(request, spec))
    return tuple(records)
