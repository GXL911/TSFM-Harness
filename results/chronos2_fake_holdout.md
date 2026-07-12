# Chronos-2 Fake Holdout Baseline

## Status

This is the current Chronos-2 AutoGluon zero-shot fake-holdout reference.

## Model

- Model name: `chronos2`
- Backend: AutoGluon `TimeSeriesPredictor`
- Preset: `chronos2`
- Forecasting mode: zero-shot
- Future covariates: not used
- Native multivariate target mode: not used
- Fine-tuning: not used

## Input contract

The input matrix has shape:

```text
X: [T, F]
```

In this adapter route, each feature column is treated as one separate univariate time series:

```text
X[:, 0] -> item_id = feature_0
X[:, 1] -> item_id = feature_1
...
X[:, F-1] -> item_id = feature_{F-1}
```

## Experiment setup

```text
T_full = 600
F = 6
H = 48
seed = 42
quantiles = [0.1, 0.5, 0.9]
```

Holdout split:

```text
X_context = X_full[:-H]
Y_true    = X_full[-H:]
```

## Reproduction command

```bash
python examples/01_holdout_eval_chronos2.py
```

## Results

```text
mae: 0.424320
rmse: 0.533790
mean_pinball_loss: 0.133247
coverage_80: 0.722222
width_80: 1.213862
```

## Adapter metadata

```text
model_name = chronos2
model_id = autogluon/chronos-2
model_family = chronos2
current_adapter_variant = autogluon_panel
input_contract = X[T,F] -> F item_id series
environment = zero
input_layout = feature_as_item
cross_feature_semantics = shared_model_independent
uncertainty_source = native_quantiles
uses_future_covariates = False
point_kind = backend_mean
```

## Interpretation

This result verifies that the Chronos-2 AutoGluon adapter can:

1. accept `X: [T, F]`;
2. produce point forecasts with shape `[H, F]`;
3. produce quantile forecasts with shape `[Q, H, F]`;
4. run through the unified `ForecastResult` contract;
5. support deterministic fake-data holdout evaluation.

This is not a claim that Chronos-2 is optimal on the fake dataset.
It is a reproducibility checkpoint for the adapter and benchmark harness.

## Known limitations

This baseline does not yet test:

- real electricity price data;
- real battery degradation data;
- future covariates;
- native multivariate Chronos-2 mode;
- rolling backtest;
- comparison against TimesFM, Moirai, or Lag-Llama.
