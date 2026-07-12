"""Minimal fake battery-like forecasting entry point.

This example mirrors the requested benchmark interface:

    X[T, F] + quantiles + pred_len -> forecast arrays

The package-level ``forecast_values`` wrapper returns arrays directly. Model
selection is explicit; this example chooses the zero-dependency ``last_value``
baseline.
"""

from __future__ import annotations

from tsfm_lab import forecast_values, make_fake_X


def main() -> None:
    X = make_fake_X(T=512, F=6, seed=42)

    point_forecast, quantile_forecasts = forecast_values(
        X=X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=24,
        model_name="last_value",
    )

    print("X shape:", X.shape)
    print("point forecast shape:", point_forecast.shape)
    print("quantile forecasts shape:", quantile_forecasts.shape)


if __name__ == "__main__":
    main()
