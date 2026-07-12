# Moirai2 Fake Holdout Baseline

## Status

This is the current Moirai2 zero-shot fake-holdout reference.

## Model

- Model name: `moirai2`
- Backend: Uni2TS + GluonTS
- Model ID: `Salesforce/moirai-2.0-R-small`
- Uni2TS version validated: `2.0.0`
- GluonTS version validated: `0.14.4`
- Torch version validated: `2.4.1+cpu`
- Environment: `zero-moirai2`
- Forecasting mode: zero-shot
- Future covariates: not used
- Native multivariate target mode: not used
- Fine-tuning: not used

## API Spike

The direct context-only prediction path was validated:

```text
PandasDataset(dict(df_context))
-> Moirai2Forecast.create_predictor(...)
-> predictor.predict(ds)
```

Observed forecast object:

```text
type: gluonts.model.forecast.QuantileForecast
num forecasts: F
mean shape: (H,)
q=0.1 shape: (H,)
q=0.5 shape: (H,)
q=0.9 shape: (H,)
samples: not exposed
```

GluonTS reports that `QuantileForecast.mean` may return the median when a separate
mean is not stored. The adapter therefore uses `forecast.quantile(0.5)` as the
point forecast and records this in `ForecastResult.metadata`.

## Input contract

```text
X: [T, F]
```

Each feature column is treated as one separate univariate series:

```text
X[:, 0] -> feature_0
X[:, 1] -> feature_1
...
X[:, F-1] -> feature_{F-1}
```

## Experiment setup

```text
T_full = 600
F = 6
H = 48
seed = 42
quantiles = [0.1, 0.5, 0.9]
context_length = 552
```

## Reproduction command

```bash
python scripts/run_fake_holdout.py --model moirai2 --T 600 --F 6 --H 48 --seed 42
```

## Results

```text
mae: 0.475525
rmse: 0.592789
mean_pinball_loss: 0.155168
coverage_80: 0.833333
width_80: 1.804883
```

## Adapter metadata

```text
model_name = moirai2
model_id = Salesforce/moirai-2.0-R-small
model_family = moirai2
current_adapter_variant = uni2ts_gluonts_univariate_panel
input_contract = X[T,F] -> F univariate GluonTS series
environment = zero-moirai2
input_layout = feature_as_item
cross_feature_semantics = shared_model_independent
uncertainty_source = native_quantiles
uses_future_covariates = False
point_kind = q0.5_median
```

## Interpretation

This result verifies that the current Moirai2 adapter can run through the same
`forecast_zero_shot` and `ForecastResult` contract used by Chronos-2 and TimesFM.

This is not a claim that Moirai2 is optimal on the fake dataset.

## Known limitations

This baseline does not test:

- real electricity price data;
- real battery degradation data;
- future covariates;
- native multivariate forecasting;
- fine-tuning;
- rolling backtest;
- Moirai 1.x or Moirai-MoE variants.

