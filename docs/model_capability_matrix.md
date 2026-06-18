# Model Capability Matrix

This document distinguishes the current adapter implementation from the broader
capabilities of each model family.

## Current Adapters

| Adapter | Current adapter input mode | Family native multivariate | Family covariates | Probabilistic output | Notes |
|---|---|---|---|---|---|
| `last_value` | `native_multivariate` | `rule_based_same_shape_no_cross_feature_learning` | `no` | `empirical_residual_quantiles` | Non-trained persistence control; repeats latest observation. |
| `seasonal_naive` | `native_multivariate` | `rule_based_same_shape_no_cross_feature_learning` | `no` | `empirical_residual_quantiles` | Non-trained seasonality control; repeats latest seasonal cycle with `seasonal_period=24` by default. |
| `moving_average` | `native_multivariate` | `rule_based_same_shape_no_cross_feature_learning` | `no` | `empirical_residual_quantiles` | Non-trained smoothing control; repeats recent rolling mean with `window=24` by default. |
| `chronos2` | `feature_as_item_univariate` | `yes_direct_pipeline` | `yes_direct_pipeline` | `quantile` | Current adapter uses AutoGluon panel path, not direct pipeline. |
| `chronos2_direct` | `native_multivariate` | `yes` | `not_current_direct_tensor_adapter` | `quantile` | Uses `predict_quantiles(inputs=[X.T.copy()])`; does not use `predict_df`, `future_df`, or covariates. |
| `timesfm` | `feature_as_item_univariate` | `not_current_hf_route` | `xreg_repo_route_not_current_hf_adapter` | `quantile` | HF adapter uses univariate `past_values` list. |
| `moirai2` | `feature_as_item_univariate` | `no` | `no` | `quantile` | Moirai2 treats multivariate data as independent univariate tasks. |
| `toto2` | `native_multivariate` | `yes` | `not_current_2_0_zero_shot_adapter` | `quantile` | Uses `target[1,F,T]` and outputs `quantiles[9,1,F,H]`. |


The baseline controls preserve the public `X[T,F]` shape and return the same
`ForecastResult` contract, but they do not learn cross-feature interactions.
Their quantile forecasts are constructed from empirical historical residual
quantiles around the rule-based point forecast.

The current Toto2 adapter is pinned through `constraints/toto2.txt`. It uses
Toto2 zero-shot inference only and does not expose Toto 1.0 fine-tuning or
exogenous covariates.

## Planned Adapters

| Adapter | Planned input mode | Why |
|---|---|---|
| `chronos2_direct_covariate` | `target_with_covariates` | Chronos2 direct pipeline supports target/covariate-informed paths. |
| `timemoe` | `point_only_feature_as_item` | Current public API is generate-style point forecasting; covariates are not current stable support. |
| `ttm_r3` | TBD | Requires point-vs-quantile contract review. |
