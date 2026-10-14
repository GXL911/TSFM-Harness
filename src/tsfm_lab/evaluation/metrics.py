"""Simple functional metrics retained for diagnostics and compatibility.

These helpers operate directly on arrays/``ForecastResult`` and return plain
floats or ``dict[str, float]``. They are useful for synthetic smoke workflows,
but they are not canonical V0.11 evaluation truth. Durable evaluation must flow
through ``EvaluationRequest -> MetricRecord -> EvaluationEvidence``.
"""

import numpy as np

from tsfm_lab.core.result import ForecastResult


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean absolute error for two aligned ``[H, F]`` arrays."""

    return float(np.mean(np.abs(y_true - y_pred)))


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Root mean squared error for two aligned ``[H, F]`` arrays."""

    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def pinball_loss(
    y_true: np.ndarray,
    q_pred: np.ndarray,
    q: float,
) -> float:
    """
    Pinball loss for one quantile.

    y_true:
        [H, F]

    q_pred:
        [H, F]
    """
    diff = y_true - q_pred
    loss = np.maximum(q * diff, (q - 1.0) * diff)
    return float(np.mean(loss))


def mean_pinball_loss(
    y_true: np.ndarray,
    result: ForecastResult,
) -> float:
    """Average pinball loss across every quantile channel in ``result``."""

    losses = []

    for qi, q in enumerate(result.quantile_levels):
        losses.append(
            pinball_loss(
                y_true=y_true,
                q_pred=result.quantiles[qi],
                q=q,
            )
        )

    return float(np.mean(losses))


def interval_coverage(
    y_true: np.ndarray,
    result: ForecastResult,
    lower: float = 0.1,
    upper: float = 0.9,
) -> float:
    """Fraction of observations inside the requested prediction interval."""

    if lower not in result.quantile_levels:
        raise ValueError(f"lower={lower} not found in quantile_levels={result.quantile_levels}")

    if upper not in result.quantile_levels:
        raise ValueError(f"upper={upper} not found in quantile_levels={result.quantile_levels}")

    lower_idx = result.quantile_levels.index(lower)
    upper_idx = result.quantile_levels.index(upper)

    lo = result.quantiles[lower_idx]
    hi = result.quantiles[upper_idx]

    inside = (y_true >= lo) & (y_true <= hi)
    return float(np.mean(inside))


def interval_width(
    result: ForecastResult,
    lower: float = 0.1,
    upper: float = 0.9,
) -> float:
    """Average width of the requested prediction interval."""

    if lower not in result.quantile_levels:
        raise ValueError(f"lower={lower} not found in quantile_levels={result.quantile_levels}")

    if upper not in result.quantile_levels:
        raise ValueError(f"upper={upper} not found in quantile_levels={result.quantile_levels}")

    lower_idx = result.quantile_levels.index(lower)
    upper_idx = result.quantile_levels.index(upper)

    lo = result.quantiles[lower_idx]
    hi = result.quantiles[upper_idx]

    return float(np.mean(hi - lo))


def quantile_crossing_rate(result: ForecastResult) -> float:
    """
    Fraction of adjacent quantile pairs that cross.

    This is a diagnostic, not a hard validator: some backend quantile forecasts
    can cross, and the harness should report that rather than silently reorder
    backend outputs.
    """
    result.validate()

    if result.quantiles.shape[0] < 2:
        return 0.0

    crossings = result.quantiles[1:] < result.quantiles[:-1]
    return float(np.mean(crossings))


def evaluate_forecast(
    y_true: np.ndarray,
    result: ForecastResult,
) -> dict[str, float]:
    """Compute the legacy fake-holdout score set for a forecast result."""

    result.validate()
    point = result.point

    if y_true.shape != point.shape:
        raise ValueError(
            f"y_true shape {y_true.shape} must match result.point shape {point.shape}."
        )

    scores = {
        "mae": mae(y_true, point),
        "rmse": rmse(y_true, point),
        "mean_pinball_loss": mean_pinball_loss(y_true, result),
    }

    if 0.1 in result.quantile_levels and 0.9 in result.quantile_levels:
        scores["coverage_80"] = interval_coverage(y_true, result, 0.1, 0.9)
        scores["width_80"] = interval_width(result, 0.1, 0.9)

    return scores
