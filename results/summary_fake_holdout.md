# Fake Holdout Reference Summary

## Status

This file is generated from:

```text
results/fake_holdout_reference.json
```

It summarizes the frozen fake-data holdout controls for non-trained classical baselines and the currently supported zero-shot TSFM adapters.

## Input contract

```text
X[T,F] -> ForecastResult(point[H,F], quantiles[Q,H,F], semantics)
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

| Model | Backend | Input layout | Cross-feature semantics | Uncertainty source | Uses future covariates | Environment | MAE | RMSE | Mean pinball | Coverage 80 | Width 80 | Point kind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Last Value | Non-trained classical baseline | joint_matrix | rule_independent | empirical_residual_quantiles | False | core | 1.360934 | 1.720802 | 0.495316 | 0.427083 | 1.882459 | last_observation |
| Seasonal Naive | Non-trained classical baseline | joint_matrix | rule_independent | empirical_residual_quantiles | False | core | 0.597398 | 0.748188 | 0.188470 | 0.777778 | 1.849534 | seasonal_lag_observation |
| Moving Average | Non-trained classical baseline | joint_matrix | rule_independent | empirical_residual_quantiles | False | core | 0.894497 | 1.106897 | 0.263451 | 0.798611 | 2.675463 | rolling_window_mean |
| Chronos-2 | AutoGluon TimeSeriesPredictor | feature_as_item | shared_model_independent | native_quantiles | False | zero | 0.424320 | 0.533790 | 0.133247 | 0.722222 | 1.213862 | backend_mean |
| Chronos2 Direct | Chronos2 direct tensor multivariate | joint_matrix | learned_joint | native_quantiles | False | zero-chronos2-direct | 0.424320 | 0.533790 | 0.133247 | 0.722222 | 1.213862 | q0.5_median |
| TimesFM 2.5 | Hugging Face Transformers | feature_as_item | shared_model_independent | native_quantiles | False | zero-timesfm25 | 0.440561 | 0.557569 | 0.138593 | 0.756944 | 1.345539 | backend_mean |
| Moirai2-small | Uni2TS + GluonTS | feature_as_item | shared_model_independent | native_quantiles | False | zero-moirai2 | 0.475525 | 0.592789 | 0.155168 | 0.833333 | 1.804883 | q0.5_median |
| Toto2-4m | Toto2 native multivariate | joint_matrix | learned_joint | native_quantiles | False | zero-toto2 | 0.470952 | 0.586333 | 0.148357 | 0.788194 | 1.485510 | q0.5_median |

Semantics note: baseline rows use `joint_matrix` layout, but their cross-feature semantics are `rule_independent`, not learned joint modeling. `chronos2` and `chronos2_direct` are separate Chronos-2 adapter routes, not two independent model families.

## Environment matrix

| Model | Environment | Validated versions |
|---|---|---|
| Last Value | `core` |  |
| Seasonal Naive | `core` |  |
| Moving Average | `core` |  |
| Chronos-2 | `zero` | `autogluon.timeseries==1.5.0`, `transformers==4.57.6` |
| Chronos2 Direct | `zero-chronos2-direct` | `python==3.11.15`, `chronos-forecasting==2.2.2`, `transformers==4.57.6`, `torch==2.12.0`, `device_map==cpu`, `cuda_available==False`, `uses_predict_df==False`, `uses_future_covariates==False` |
| TimesFM 2.5 | `zero-timesfm25` | `transformers==5.6.2` |
| Moirai2-small | `zero-moirai2` | `uni2ts==2.0.0`, `gluonts==0.14.4`, `torch==2.4.1+cpu` |
| Toto2-4m | `zero-toto2` | `python==3.12.13`, `toto-2==0.2.0`, `torch==2.11.0+cpu`, `toto2_source==git+https://github.com/DataDog/toto.git@c5dab989dfa06c97d515a290bb696911c7fddd2b#subdirectory=toto2`, `device==cpu`, `cuda_available==False` |

## Forecast semantics notes

- `last_value`: input_layout=`joint_matrix`; cross_feature_semantics=`rule_independent`; uncertainty_source=`empirical_residual_quantiles`; uses_future_covariates=`False`. Persistence control. Forecast point repeats the latest observation for every horizon; quantiles are point plus empirical one-step residual quantiles.
- `seasonal_naive`: input_layout=`joint_matrix`; cross_feature_semantics=`rule_independent`; uncertainty_source=`empirical_residual_quantiles`; uses_future_covariates=`False`. Seasonality control with seasonal_period=24. Forecast point repeats the latest observed seasonal cycle; quantiles are point plus empirical seasonal residual quantiles.
- `moving_average`: input_layout=`joint_matrix`; cross_feature_semantics=`rule_independent`; uncertainty_source=`empirical_residual_quantiles`; uses_future_covariates=`False`. Smoothing control with window=24. Forecast point repeats the recent rolling mean; quantiles are point plus empirical rolling-mean residual quantiles.
- `chronos2`: input_layout=`feature_as_item`; cross_feature_semantics=`shared_model_independent`; uncertainty_source=`native_quantiles`; uses_future_covariates=`False`. Current AutoGluon adapter uses feature-as-item mode. Chronos2Pipeline supports direct multivariate/covariate-informed paths, but those are not exposed in this adapter.
- `chronos2_direct`: input_layout=`joint_matrix`; cross_feature_semantics=`learned_joint`; uncertainty_source=`native_quantiles`; uses_future_covariates=`False`. Uses Chronos2Pipeline.predict_quantiles(inputs=[X.T.copy()]). Does not use predict_df, future_df, or covariates.
- `timesfm`: input_layout=`feature_as_item`; cross_feature_semantics=`shared_model_independent`; uncertainty_source=`native_quantiles`; uses_future_covariates=`False`. Current Transformers adapter uses a list of univariate past_values. TimesFM repo has XReg covariate support, but this HF adapter does not use it.
- `moirai2`: input_layout=`feature_as_item`; cross_feature_semantics=`shared_model_independent`; uncertainty_source=`native_quantiles`; uses_future_covariates=`False`. Moirai2 treats multivariate data as independent univariate tasks and does not support cross-variate forecasting.
- `toto2`: input_layout=`joint_matrix`; cross_feature_semantics=`learned_joint`; uncertainty_source=`native_quantiles`; uses_future_covariates=`False`. Toto2 uses target[1,F,T] and outputs quantiles[9,1,F,H]. This adapter does not use fine-tuning or exogenous covariates.

## Diagnostic extrema on frozen fake holdout

- Smallest MAE in this synthetic adapter check: `chronos2` (0.424320).
- Smallest RMSE in this synthetic adapter check: `chronos2` (0.533790).
- Smallest mean pinball loss in this synthetic adapter check: `chronos2` (0.133247).
- Closest 80% interval coverage to nominal 0.8 in this synthetic adapter check: `moving_average` (0.798611).

These extrema are adapter sanity diagnostics, not model-quality rankings.

## Interpretation policy

- This benchmark is an adapter sanity benchmark, not a model-quality leaderboard.
- Metrics are computed on synthetic fake data only.
- Backend environments are isolated and not directly comparable as production deployments.
- Coverage and interval width should be interpreted together.
- Non-trained baseline controls validate the shared ForecastResult contract and metric pipeline.
- Classical controls and TSFM adapters should not be interpreted as a real-data leaderboard until the real-data protocol is frozen.

## Source result files

- `last_value`: `results/last_value_fake_holdout.md`
- `seasonal_naive`: `results/seasonal_naive_fake_holdout.md`
- `moving_average`: `results/moving_average_fake_holdout.md`
- `chronos2`: `results/chronos2_fake_holdout.md`
- `chronos2_direct`: `results/chronos2_direct_fake_holdout.md`
- `timesfm`: `results/timesfm_fake_holdout.md`
- `moirai2`: `results/moirai2_fake_holdout.md`
- `toto2`: `results/toto2_fake_holdout.md`
