# Chronos2 Direct Fake Holdout Baseline

## Status

This is the current Chronos2 direct tensor/list native multivariate fake-holdout reference.

## Model

- Model name: `chronos2_direct`
- Backend: Chronos2 direct tensor multivariate
- Model ID: `amazon/chronos-2`
- Chronos package version validated: `chronos-forecasting==2.2.2`
- Transformers version validated: `4.57.6`
- Torch version validated: `2.12.0`
- Python version validated: `3.11.15`
- Environment: `zero-chronos2-direct`
- Forecasting mode: zero-shot
- Future covariates: not used
- Native multivariate target mode: used
- `predict_df`: not used

## Reproducibility

```text
model_name = chronos2_direct
model_id = amazon/chronos-2
input_contract = X[T,F] -> inputs=[X.T.copy()]
input_layout = joint_matrix
cross_feature_semantics = learned_joint
uncertainty_source = native_quantiles
uses_future_covariates = False
environment = zero-chronos2-direct

python = 3.11.15
chronos-forecasting = 2.2.2
transformers = 4.57.6
torch = 2.12.0
device_map = cpu
cuda_available = False

point_kind = q0.5_median
uses_future_covariates = False
uses_predict_df = False
```

## API Diagnostic

The runtime diagnostic validated the direct tensor/list path:

```text
X[T,F] -> inputs=[X.T]
pipeline.predict_quantiles(...)
-> quantiles[0][F,H,Q]
-> mean[0][F,H]
```

The same environment also validated `predict_df` with single-target,
multi-target, `future_df`, and multi-target `future_df` cases. Those paths are
not exposed by this adapter.

## Input contract

```text
X: [T, F]
```

Chronos2 direct preserves the feature dimension as one native multivariate task:

```text
X[T,F] -> X.T.copy()[F,T] -> inputs=[X.T.copy()]
```

## Output contract

```text
raw quantiles[0]: [F, H, Q]
raw mean[0]:      [F, H]
point:            [H, F]
quantiles:        [Q, H, F]
```

Chronos2 returns q0.5 median as `mean` in this path.

## Experiment setup

```text
T_full = 600
F = 6
H = 48
seed = 42
quantiles = [0.1, 0.5, 0.9]
X_context = X_full[:-H]
Y_true = X_full[-H:]
```

## Reproduction command

```bash
python scripts/run_fake_holdout.py --model chronos2_direct --T 600 --F 6 --H 48 --seed 42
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
model_family = chronos2
current_adapter_variant = direct_tensor_joint_quantiles
input_contract = X[T,F] -> inputs=[X.T.copy()]
input_layout = joint_matrix
cross_feature_semantics = learned_joint
uncertainty_source = native_quantiles
uses_future_covariates = False
point_kind = q0.5_median
raw_quantiles_shape = [6, 48, 3]
raw_mean_shape = [6, 48]
device_map = cpu
batch_size = 256
uses_predict_df = False
```

## Interpretation

This result verifies that the direct Chronos2 tensor/list API can run through
the same `forecast_zero_shot` and `ForecastResult` contract as the other
backends while using native multivariate input internally.

This is not a claim that Chronos2 direct is optimal on the fake dataset.

## Known limitations

This baseline does not test:

- real electricity price data;
- real battery degradation data;
- `predict_df`;
- future covariates;
- rolling backtest;
- production deployment performance.
