# Backend Adapter Contract

This document defines the stable contract that every zero-shot forecasting backend
must follow.

## Public Input Tensor Contract

Every backend adapter receives:

```text
X: [T, F]
```

where:

- `T` is the number of timesteps;
- `F` is the number of feature columns.

This public shape is stable across backends. The backend-specific interpretation
of `F` is recorded separately as `adapter_input_mode`.

## Adapter Input Mode

`adapter_input_mode` describes how the current adapter implementation interprets
`X[T,F]`.

Supported values:

- `feature_as_item_univariate`
- `native_multivariate`
- `target_with_covariates`
- `api_multiseries`
- `point_only_feature_as_item`

### Feature-As-Item Univariate

Each feature column is treated as one independent univariate series:

```text
X[:, 0] -> series_0
X[:, 1] -> series_1
...
X[:, F-1] -> series_{F-1}
```

Current adapters:

- `chronos2`
- `timesfm`
- `moirai2`

### Native Multivariate

The feature dimension is preserved as a native multivariate target:

```text
X[T,F] -> target[1,F,T]
```

Planned adapter:

- `toto2`

### Target With Covariates

Target columns and covariate columns are separated explicitly.

Planned variant:

- `chronos2_direct_covariate`

### API Multiseries

The backend accepts multiple independent series through a hosted or external API.

### Point-Only Feature-As-Item

The adapter treats each feature column as one independent univariate series, but
only point forecasts are available from the backend.

## Model-Family Capabilities

Model-family capabilities describe what the broader model family may support,
independently of what the current adapter exposes.

Examples:

- Chronos-2 family supports direct multivariate/covariate-informed forecasting,
  but the current `chronos2` adapter uses AutoGluon feature-as-item mode.
- TimesFM repo routes include XReg covariate support, but the current
  `timesfm` adapter uses the Hugging Face Transformers univariate-list route.
- Moirai2 treats multivariate data as independent univariate tasks.

Reference results must record both:

```text
adapter_input_mode
model_family_capabilities
```

This prevents the benchmark summary from confusing a current adapter limitation
with the broader capability of the model family.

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
    "adapter_input_mode": "...",
    "model_family": "...",
    "current_adapter_variant": "...",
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
