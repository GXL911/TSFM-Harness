"""Minimal fake battery-like forecasting entry point.

This example mirrors the smallest wrapper requested in early discussions:

    X[T, F] + quantiles + pred_len -> forecast values

The default route uses ``seasonal_naive`` so the example runs without installing
any heavy TSFM backend. In a backend-specific environment, change
``MODEL_NAME`` to a TSFM adapter such as ``chronos2_direct``.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from tsfm_lab import forecast_zero_shot, make_fake_X

# Smoke-test route that works with the core package only.
# To run a TSFM backend instead, install the backend extra and change this to
# e.g. "chronos2_direct", "timesfm", "moirai2", or "toto2".
MODEL_NAME = "seasonal_naive"


def forecast(
    X: np.ndarray,
    quantiles: Sequence[float],
    pred_len: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Forecast from a Timestep x Feature matrix.

    Parameters
    ----------
    X:
        Historical matrix with shape ``[T, F]``.
    quantiles:
        Forecast quantile levels, for example ``[0.1, 0.5, 0.9]``.
    pred_len:
        Number of future steps to predict.

    Returns
    -------
    tuple[np.ndarray, np.ndarray]
        ``point`` with shape ``[pred_len, F]`` and ``quantiles`` with shape
        ``[len(quantiles), pred_len, F]``.
    """
    result = forecast_zero_shot(
        X=X,
        quantiles=quantiles,
        pred_len=pred_len,
        model_name=MODEL_NAME,
    )
    return result.point, result.quantiles


def main() -> None:
    X = make_fake_X(T=512, F=6, seed=42)

    point, quantile_forecast = forecast(
        X=X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=24,
    )

    print("X shape:", X.shape)
    print("point shape:", point.shape)
    print("quantiles shape:", quantile_forecast.shape)


if __name__ == "__main__":
    main()
