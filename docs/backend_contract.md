# Backend Adapter Contract

This document defines the stable contract that every zero-shot forecasting backend
must follow.

## Public Input Contract

Every backend adapter receives:

```text
X: [T, F]
```

where:

- `T` is the number of timesteps;
- `F` is the number of feature columns / univariate series.

In the current v0.x scope, each feature column is treated as one separate
univariate series.

```text
X[:, 0] -> feature_0
X[:, 1] -> feature_1
...
X[:, F-1] -> feature_{F-1}
```

## Public Output Contract

Every backend must return `ForecastResult`.

```text
ForecastResult.mean:      [H, F]
ForecastResult.quantiles: [Q, H, F]
```

where:

- `H` is the forecast horizon;
- `Q` is the number of requested quantiles.

## Required Metadata

Every backend must include the following fields in `ForecastResult.metadata`
when available:

```python
{
    "backend": "...",
    "model_id": "...",
    "input_contract": "...",
    "uses_future_covariates": False,
    "native_multivariate_mode": False,
}
```

Backend-specific metadata is encouraged, such as:

```python
{
    "context_length": ...,
    "point_forecast_source": "...",
    "forecast_object_types": [...],
    "source_quantiles": [...],
}
```

## Dependency Policy

Core package imports must remain lightweight.

The following modules must not import heavy backend dependencies at module import
time:

```text
tsfm_lab.__init__
tsfm_lab.core.*
tsfm_lab.data.*
tsfm_lab.evaluation.*
tsfm_lab.visualization.*
```

Heavy dependencies must be lazy-imported inside backend adapters.

Examples:

- AutoGluon only inside `chronos2_autogluon.py`;
- Transformers / torch only inside `timesfm_transformers.py`;
- Uni2TS / GluonTS only inside `moirai2_uni2ts.py`.

## Environment Policy

Backends are not required to coexist in one Python environment.

Each backend may have a dedicated environment if upstream dependencies conflict.

A backend is considered validated only if:

1. `pip check` passes in its backend environment;
2. backend quickstart passes;
3. fake holdout benchmark passes;
4. frozen result is recorded under `results/`;
5. validated package versions are recorded in `docs/envs.md`.

## Model Loading Integrity

If a backend loads pretrained weights, the adapter must fail fast when it detects
wrong model class, wrong config type, missing core weights, or mismatched weights.

Examples:

- TimesFM 2.5 must use `TimesFm2_5ModelForPrediction`.
- TimesFM 2.5 must not fallback to `TimesFmModelForPrediction`.
- If loading information reports missing or mismatched core weights, the adapter
  must raise an error.

## Forecast Extraction Policy

Adapters must not expose backend-specific forecast objects through public APIs.

Examples:

- AutoGluon `TimeSeriesDataFrame` must be converted to `ForecastResult`.
- Transformers tensors must be converted to NumPy arrays and then `ForecastResult`.
- GluonTS forecast objects must be converted to `ForecastResult`.

## Evaluation Policy

The fake holdout benchmark is a sanity benchmark for adapter correctness.

It should not be interpreted as a general model-quality leaderboard.

Coverage and interval width must be interpreted together.
