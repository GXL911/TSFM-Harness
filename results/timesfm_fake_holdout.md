# TimesFM Fake Holdout Baseline

## Status

This is the current TimesFM zero-shot fake-holdout reference.

## Model

- Model name: `timesfm`
- Backend: Hugging Face Transformers
- Model ID: `google/timesfm-2.5-200m-transformers`
- Transformers version validated: `5.6.2`
- Environment: `zero-timesfm25`
- Model class: `TimesFm2_5ModelForPrediction`
- Forecasting mode: zero-shot
- Future covariates: not used
- XReg: not used
- Fine-tuning: not used

## Loading Integrity

The checkpoint was validated in an isolated environment:

```text
model class: TimesFm2_5ModelForPrediction
model_type: timesfm2_5
missing_keys: 0
unexpected_keys: 0
mismatched_keys: 0
```

This baseline was validated in a TimesFM-specific environment. It should not be
interpreted as proof that Chronos-2 and TimesFM 2.5 can currently run from the same
Python environment.

Known dependency split:

```text
Chronos-2 / AutoGluon: transformers < 4.58
TimesFM 2.5:          transformers >= 5.6.2
```

## Input contract

```text
X: [T, F]
```

Each feature column is treated as one separate univariate series:

```text
X[:, 0] -> past_values[0]
X[:, 1] -> past_values[1]
...
X[:, F-1] -> past_values[F-1]
```

## Experiment setup

```text
T_full = 600
F = 6
H = 48
seed = 42
quantiles = [0.1, 0.5, 0.9]
```

## Reproduction command

```bash
python scripts/run_fake_holdout.py --model timesfm --T 600 --F 6 --H 48 --seed 42
```

## Results

```text
mae: 0.440561
rmse: 0.557569
mean_pinball_loss: 0.138593
coverage_80: 0.756944
width_80: 1.345539
```

## Adapter metadata

```text
model_name = timesfm
model_id = google/timesfm-2.5-200m-transformers
model_family = timesfm2_5
current_adapter_variant = hf_transformers_univariate_list
input_contract = X[T,F] -> F univariate TimesFM series
environment = zero-timesfm25
input_layout = feature_as_item
cross_feature_semantics = shared_model_independent
uncertainty_source = native_quantiles
uses_future_covariates = False
point_kind = backend_mean
```

## Interpretation

This result verifies that the TimesFM adapter can run through the same
`forecast_zero_shot` and `ForecastResult` contract used by Chronos-2.

This is not a claim that TimesFM is optimal on the fake dataset.

## Known limitations

This baseline does not test:

- real electricity price data;
- real battery degradation data;
- future covariates;
- XReg;
- fine-tuning;
- rolling backtest;
- recursive horizon extension.
