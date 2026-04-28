# TimesFM Fake Holdout Baseline Blocked

## Status

The real TimesFM fake holdout baseline is blocked.

## Reason

The current local environment does not expose the required Transformers class:

```python
from transformers import TimesFm2_5ModelForPrediction
```

The unsafe fallback attempt used `TimesFmModelForPrediction` and emitted:

```text
You are using a model of type timesfm2_5 to instantiate a model of type timesfm.
Some weights of TimesFmModelForPrediction were not initialized ...
```

That means the `google/timesfm-2.5-200m-transformers` checkpoint was not loaded with
the correct TimesFM 2.5 model class. Many weights were randomly initialized, so any
forecast metrics from that run are invalid as zero-shot TimesFM 2.5 results.

## Policy

The TimesFM adapter must not fallback to `TimesFmModelForPrediction`.

It must require:

```python
from transformers import TimesFm2_5ModelForPrediction
```

If this import fails, the adapter should raise a clear error and refuse to run.

## Current Usable Evidence

The unsafe fallback run still revealed the expected output shape contract:

```text
model.config.quantiles: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
model.config.horizon_length: 128
model.config.context_length: 16384
mean_predictions: torch.Size([2, 128])
full_predictions: torch.Size([2, 128, 10])
```

This evidence is sufficient for converter mock tests, but not for real benchmark
results.

## Next Step

Run the real TimesFM baseline only after the installed Transformers package supports
`TimesFm2_5ModelForPrediction` and the checkpoint loads without missing weights.
