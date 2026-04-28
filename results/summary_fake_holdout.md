# Fake Holdout Reference Summary

## Status

This file is generated from:

```text
results/fake_holdout_reference.json
```

It summarizes the frozen fake-data holdout baselines for the currently supported zero-shot forecasting backends.

## Input contract

```text
X[T,F] -> ForecastResult(mean[H,F], quantiles[Q,H,F])
```

## Benchmark setup

```text
T_full = 600
F = 6
H = 48
seed = 42
quantiles = [0.1, 0.5, 0.9]
X_context = X_full[:-H]
Y_true = X_full[-H:]
```

## Reference metrics

| Model | Backend | Adapter input mode | Family native MV | Environment | MAE | RMSE | Mean pinball | Coverage 80 | Width 80 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Chronos-2 | AutoGluon TimeSeriesPredictor | feature_as_item_univariate | yes_direct_pipeline | zero | 0.424320 | 0.533790 | 0.133247 | 0.722222 | 1.213862 |
| TimesFM 2.5 | Hugging Face Transformers | feature_as_item_univariate | not_current_hf_route | zero-timesfm25 | 0.440561 | 0.557569 | 0.138593 | 0.756944 | 1.345539 |
| Moirai2-small | Uni2TS + GluonTS | feature_as_item_univariate | no | zero-moirai2 | 0.475525 | 0.592789 | 0.155168 | 0.833333 | 1.804883 |

## Environment matrix

| Model | Environment | Validated versions |
|---|---|---|
| Chronos-2 | `zero` | `autogluon.timeseries==1.5.0`, `transformers==4.57.6` |
| TimesFM 2.5 | `zero-timesfm25` | `transformers==5.6.2` |
| Moirai2-small | `zero-moirai2` | `uni2ts==2.0.0`, `gluonts==0.14.4`, `torch==2.4.1+cpu` |

## Adapter mode and model-family capability notes

- `chronos2`: adapter_input_mode=`feature_as_item_univariate`; family_native_multivariate=`yes_direct_pipeline`; covariates=`yes_direct_pipeline`; probabilistic=`quantile`. Current AutoGluon adapter uses feature-as-item mode. Chronos2Pipeline supports direct multivariate/covariate-informed paths, but those are not exposed in this adapter.
- `timesfm`: adapter_input_mode=`feature_as_item_univariate`; family_native_multivariate=`not_current_hf_route`; covariates=`xreg_repo_route_not_current_hf_adapter`; probabilistic=`quantile`. Current Transformers adapter uses a list of univariate past_values. TimesFM repo has XReg covariate support, but this HF adapter does not use it.
- `moirai2`: adapter_input_mode=`feature_as_item_univariate`; family_native_multivariate=`no`; covariates=`no`; probabilistic=`quantile`. Moirai2 treats multivariate data as independent univariate tasks and does not support cross-variate forecasting.

## Diagnostic notes

- Lowest MAE on this fake holdout run: `chronos2` (0.424320).
- Lowest RMSE on this fake holdout run: `chronos2` (0.533790).
- Lowest mean pinball loss on this fake holdout run: `chronos2` (0.133247).
- Closest 80% interval coverage to nominal 0.8: `moirai2` (0.833333).

These notes are adapter sanity diagnostics, not a general model ranking.

## Interpretation policy

- This benchmark is an adapter sanity benchmark, not a model-quality leaderboard.
- Metrics are computed on synthetic fake data only.
- Backend environments are isolated and not directly comparable as production deployments.
- Coverage and interval width should be interpreted together.

## Source result files

- `chronos2`: `results/chronos2_fake_holdout.md`
- `timesfm`: `results/timesfm_fake_holdout.md`
- `moirai2`: `results/moirai2_fake_holdout.md`
