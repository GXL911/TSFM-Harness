# TimesFM Adapter Plan

## Status

Planned for v0.2.

This document defines how the TimesFM adapter fits into the existing `tsfm_lab`
zero-shot forecasting contract.

## Target model

Primary target:

```text
google/timesfm-2.5-200m-transformers
```

Primary backend:

```text
Hugging Face Transformers
```

Primary model class:

```python
from transformers import TimesFm2_5ModelForPrediction
```

## Why Transformers Backend First?

The official Google Research repo is the canonical implementation, but the current
TimesFM 2.5 installation path is repo clone plus editable installation.

For this project, v0.2 should preserve the existing clean packaging style:

```bash
pip install -e ".[timesfm]"
```

The Transformers checkpoint is converted from the official TimesFM 2.5 PyTorch
checkpoint and is designed to preserve the original architecture and forecasting
behavior.

## Existing Project Contract

Every adapter must implement:

```python
forecast(
    X: np.ndarray,          # [T, F]
    quantiles: list[float],
    pred_len: int,
) -> ForecastResult
```

Every adapter must return:

```text
ForecastResult.mean:      [H, F]
ForecastResult.quantiles: [Q, H, F]
```

## TimesFM Input Format

TimesFM 2.5 accepts:

```python
past_values: Sequence[torch.Tensor]
```

Each tensor is one 1D time series.

The adapter maps:

```text
X[:, 0] -> past_values[0]
X[:, 1] -> past_values[1]
...
X[:, F-1] -> past_values[F-1]
```

This matches the current feature-as-item contract.

## Frequency Handling

TimesFM 2.5 removed the older frequency indicator.

The adapter should not expose or construct `frequency_input`.

## Output Format

The Transformers model returns:

```python
outputs.mean_predictions
outputs.full_predictions
```

Expected shapes:

```text
mean_predictions: [F, L]
full_predictions: [F, L, C]
```

The adapter converts these into:

```text
mean:      [H, F]
quantiles: [Q, H, F]
```

## Quantile Policy

v0.2 supports only quantiles exposed by the model config.

The expected default set is:

```text
0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9
```

If the user requests unsupported quantiles, the adapter should raise a clear error.

Do not silently interpolate arbitrary quantiles.

## Full Prediction Channel Mapping

The converter should handle both cases defensively:

1. `C == len(source_quantiles) + 1`

   - channel 0 is backend point/mean-style channel
   - channels 1.. map to source quantiles

2. `C == len(source_quantiles)`

   - channels map directly to source quantiles

Anything else should raise a clear error.

The point forecast should always come from `outputs.mean_predictions`, not from
`full_predictions`.

## Horizon Policy

The adapter requests a forecast from the backend, but it must not assume the backend
can always return the requested horizon.

If returned length `L < pred_len`, raise a clear error.

For v0.2, do not implement recursive extension beyond the native returned horizon.

## Dependency Policy

Core package must not depend on torch or transformers.

Add optional dependency group:

```toml
[project.optional-dependencies]
timesfm = [
    "torch",
    "transformers",
    "accelerate",
]
```

The adapter must lazy-import torch and transformers.

Chronos-2 and TimesFM 2.5 should be installed in separate environments for now:

```text
chronos2 extra -> AutoGluon / Chronos -> transformers < 4.58
timesfm extra  -> TimesFM 2.5       -> transformers >= 5.6.2
```

Do not install `.[chronos2,timesfm]` together until the upstream dependency ranges
become compatible.

## Adapter File

```text
src/tsfm_lab/adapters/timesfm_transformers.py
```

Class:

```python
TimesFMTransformersForecaster
```

Registry key:

```text
timesfm
```

## Testing Strategy

Do not load the real TimesFM model in unit tests.

Unit tests should cover:

1. quantile validation;
2. full prediction conversion when `C = len(source_quantiles) + 1`;
3. full prediction conversion when `C = len(source_quantiles)`;
4. unsupported quantiles raise clear errors;
5. returned shapes:

   - mean: `[H, F]`
   - quantiles: `[Q, H, F]`

Real model loading should happen only in examples or benchmark scripts.

## v0.2 Acceptance Criteria

The following must pass:

```bash
pytest
ruff check .
python examples/02_quickstart_timesfm.py
python scripts/run_fake_holdout.py --model timesfm --T 600 --F 6 --H 48 --seed 42
```

After validation, freeze the result in:

```text
results/timesfm_fake_holdout.md
```

## API Spike Notes

Initial local spike environment:

```text
transformers = 4.57.6
model_id = google/timesfm-2.5-200m-transformers
```

This environment does not expose:

```python
from transformers import TimesFm2_5ModelForPrediction
```

It only exposes the older `TimesFmModelForPrediction` / `TimesFmConfig` API. Loading
the TimesFM 2.5 checkpoint with the older class emits:

```text
You are using a model of type timesfm2_5 to instantiate a model of type timesfm.
```

and reports many newly initialized weights. That fallback must not be used for the
real adapter or benchmark results.

The unsafe fallback run still revealed the expected output shape contract:

```text
model.config.quantiles: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
model.config.horizon_length: 128
model.config.context_length: 16384
mean_predictions: torch.Size([2, 128])
full_predictions: torch.Size([2, 128, 10])
```

Implications:

- converter mock tests can proceed using `full_predictions` channel count `C = 10`;
- the real adapter must lazy-import `TimesFm2_5ModelForPrediction`;
- the real adapter must lazy-import `TimesFm2_5ModelForPrediction`;
- v0.2 real-model acceptance requires a Transformers build that provides
  `TimesFm2_5ModelForPrediction`.

Follow-up isolation environment:

```text
environment = zero-timesfm25
transformers = 5.6.2
```

This environment successfully exposed the correct class:

```python
from transformers import TimesFm2_5ModelForPrediction
```

The integrity-checked spike passed:

```text
model class: TimesFm2_5ModelForPrediction
model_type: timesfm2_5
missing_keys: 0
unexpected_keys: 0
mismatched_keys: 0
model.config.quantiles: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
model.config.horizon_length: 128
model.config.context_length: 16384
mean_predictions: torch.Size([2, 128])
full_predictions: torch.Size([2, 128, 10])
```

TimesFM fake holdout then passed through the shared benchmark script:

```text
mae: 0.440561
rmse: 0.557569
mean_pinball_loss: 0.138593
coverage_80: 0.756944
width_80: 1.345539
```

Compatibility check:

```text
zero environment:
  chronos2 extra
  transformers = 4.57.6
  pip check: pass
  Chronos-2 quickstart: pass

zero-timesfm25 environment:
  timesfm extra
  transformers = 5.6.2
  TimesFM 2.5 integrity spike: pass
  TimesFM quickstart: pass
  TimesFM fake holdout: pass
```

Installing `timesfm` into the Chronos environment upgraded Transformers to 5.6.2
and broke AutoGluon / Chronos requirements:

```text
autogluon-timeseries 1.5.0 requires transformers[sentencepiece]<4.58,>=4.51.0
chronos-forecasting 2.2.2 requires transformers<5,>=4.41
```
