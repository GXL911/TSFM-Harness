from __future__ import annotations

import numpy as np

from tsfm_lab.evaluation.contracts import EvaluationRequest
from tsfm_lab.evaluation.records import (
    MetricFamily,
    MetricRecord,
    MetricStatus,
    ReductionKind,
    finalize_reduction,
)


def _identity_kwargs(request: EvaluationRequest) -> dict[str, object]:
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
    }


def _record(
    request: EvaluationRequest,
    *,
    metric_name: str,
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
        **_identity_kwargs(request),
        metric_name=metric_name,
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
    *,
    metric_name: str,
    family: MetricFamily,
    reason: str,
    dimensions: dict[str, object] | None = None,
) -> MetricRecord:
    return MetricRecord(
        **_identity_kwargs(request),
        metric_name=metric_name,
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


def evaluate_request(request: EvaluationRequest) -> tuple[MetricRecord, ...]:
    """Evaluate one committed forecast without collapsing job/origin identity."""

    if not isinstance(request, EvaluationRequest):
        raise TypeError("request must be an EvaluationRequest.")

    y_true = request.target.values.astype(np.float64, copy=False)
    point = request.forecast.point.astype(np.float64, copy=False)
    feature_dimensions = {"feature_names": list(request.target.feature_names)}

    absolute_error = np.abs(y_true - point)
    squared_error = (y_true - point) ** 2
    point_count = int(y_true.size)

    records: list[MetricRecord] = [
        _record(
            request,
            metric_name="mae",
            family=MetricFamily.POINT_ACCURACY,
            numerator=float(np.sum(absolute_error)),
            normalizer=float(point_count),
            sample_count=point_count,
            reduction=ReductionKind.MEAN,
            dimensions=feature_dimensions,
        ),
        _record(
            request,
            metric_name="rmse",
            family=MetricFamily.POINT_ACCURACY,
            numerator=float(np.sum(squared_error)),
            normalizer=float(point_count),
            sample_count=point_count,
            reduction=ReductionKind.ROOT_MEAN,
            dimensions=feature_dimensions,
        ),
    ]

    quantile_levels = tuple(float(value) for value in request.forecast.quantile_levels)
    quantile_dimensions = {
        **feature_dimensions,
        "quantile_levels": list(quantile_levels),
    }
    if quantile_levels:
        quantiles = request.forecast.quantiles.astype(np.float64, copy=False)
        losses = []
        for index, quantile in enumerate(quantile_levels):
            diff = y_true - quantiles[index]
            losses.append(np.maximum(quantile * diff, (quantile - 1.0) * diff))
        stacked = np.stack(losses, axis=0)
        records.append(
            _record(
                request,
                metric_name="mean_pinball_loss",
                family=MetricFamily.PROBABILISTIC_ACCURACY,
                numerator=float(np.sum(stacked)),
                normalizer=float(stacked.size),
                sample_count=int(stacked.size),
                reduction=ReductionKind.MEAN,
                dimensions=quantile_dimensions,
            )
        )
    else:
        records.append(
            _not_applicable(
                request,
                metric_name="mean_pinball_loss",
                family=MetricFamily.PROBABILISTIC_ACCURACY,
                reason="forecast artifact contains no quantile forecasts.",
                dimensions=quantile_dimensions,
            )
        )

    interval_dimensions = {
        **feature_dimensions,
        "lower_quantile": 0.1,
        "upper_quantile": 0.9,
        "nominal_coverage": 0.8,
    }
    if 0.1 in quantile_levels and 0.9 in quantile_levels:
        lower_index = quantile_levels.index(0.1)
        upper_index = quantile_levels.index(0.9)
        lower = request.forecast.quantiles[lower_index].astype(np.float64, copy=False)
        upper = request.forecast.quantiles[upper_index].astype(np.float64, copy=False)
        inside = (y_true >= lower) & (y_true <= upper)
        widths = upper - lower
        records.extend(
            [
                _record(
                    request,
                    metric_name="coverage_80",
                    family=MetricFamily.CALIBRATION,
                    numerator=float(np.count_nonzero(inside)),
                    normalizer=float(inside.size),
                    sample_count=int(inside.size),
                    reduction=ReductionKind.MEAN,
                    dimensions=interval_dimensions,
                ),
                _record(
                    request,
                    metric_name="width_80",
                    family=MetricFamily.CALIBRATION,
                    numerator=float(np.sum(widths)),
                    normalizer=float(widths.size),
                    sample_count=int(widths.size),
                    reduction=ReductionKind.MEAN,
                    dimensions=interval_dimensions,
                ),
            ]
        )
    else:
        missing = [
            str(level)
            for level in (0.1, 0.9)
            if level not in quantile_levels
        ]
        reason = (
            "required interval quantiles are unavailable: "
            + ", ".join(missing)
            + "."
        )
        records.extend(
            [
                _not_applicable(
                    request,
                    metric_name="coverage_80",
                    family=MetricFamily.CALIBRATION,
                    reason=reason,
                    dimensions=interval_dimensions,
                ),
                _not_applicable(
                    request,
                    metric_name="width_80",
                    family=MetricFamily.CALIBRATION,
                    reason=reason,
                    dimensions=interval_dimensions,
                ),
            ]
        )

    return tuple(records)
