# Toto2 Fake Holdout Baseline

## Status

This is the current Toto2 zero-shot native multivariate reference result.

## Model

- Model name: `toto2`
- Backend: Toto2 native multivariate
- Model ID: `Datadog/Toto-2.0-4m`
- Toto2 package version validated: `0.2.0`
- Torch version validated: `2.11.0+cpu`
- Python version validated: `3.12.13`
- Environment: `zero-toto2`
- Forecasting mode: zero-shot
- Future covariates: not used
- Native multivariate target mode: used
- Fine-tuning: not used

## Reproducibility

```text
toto2_source = git+https://github.com/DataDog/toto.git@c5dab989dfa06c97d515a290bb696911c7fddd2b#subdirectory=toto2
toto-2 = 0.2.0
python = 3.12.13
torch = 2.11.0+cpu
device = cpu
cuda_available = False
model_id = Datadog/Toto-2.0-4m
input_contract = X[T,F] -> target[1,F,T]
input_layout = joint_matrix
cross_feature_semantics = learned_joint
uncertainty_source = native_quantiles
uses_future_covariates = False
decode_block_size = None
has_missing_values = False
context_patch_size = 32
original_context_len = 552
effective_context_len = 544
raw_output_shape = [9, 1, 6, 48]
```

## API Diagnostic

The Toto2 native tensor path was validated:

```text
X[T,F] -> target[1,F,T]
model.forecast(...)
-> quantiles[9,1,F,H]
```

Observed diagnostic output:

```text
target shape: (1, 6, 256)
target_mask shape: (1, 6, 256)
series_ids shape: (1, 6)
output type: torch.Tensor
output shape: (9, 1, 6, 48)
output_head.knots: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
```

## Input contract

```text
X: [T, F]
```

Toto2 preserves the feature dimension as one native multivariate sequence:

```text
X[T,F] -> X.T[F,T] -> target[1,F,T]
```

## Output contract

```text
raw quantiles: [9, 1, F, H]
point:         [H, F] using q0.5 median
quantiles:     [Q, H, F]
```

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

Toto2 requires patch-aligned context length. For this run:

```text
context_patch_size = 32
original_context_len = 552
effective_context_len = 544
```

The adapter keeps the most recent patch-aligned context window.

## Reproduction command

```bash
python scripts/run_fake_holdout.py --model toto2 --T 600 --F 6 --H 48 --seed 42
```

## Results

```text
mae: 0.470952
rmse: 0.586333
mean_pinball_loss: 0.148357
coverage_80: 0.788194
width_80: 1.485510
```

## Adapter metadata

```text
model_family = toto2
current_adapter_variant = joint_tensor_native_quantiles
input_contract = X[T,F] -> target[1,F,T]
input_layout = joint_matrix
cross_feature_semantics = learned_joint
uncertainty_source = native_quantiles
uses_future_covariates = False
source_quantiles = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
point_kind = q0.5_median
raw_output_shape = [9, 1, 6, 48]
device = cpu
dtype = float32
decode_block_size = None
has_missing_values = False
```

## Interpretation

This result verifies that the Toto2 adapter can run through the same
`forecast_zero_shot` and `ForecastResult` contract used by the other adapters,
while using native multivariate input internally.

This is not a claim that Toto2 is optimal on the fake dataset.

## Known limitations

This baseline does not test:

- real electricity price data;
- real battery degradation data;
- exogenous covariates;
- missing-value contexts;
- fine-tuning;
- rolling backtest;
- larger Toto2 checkpoints.
