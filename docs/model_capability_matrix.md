# Model Capability Matrix

This document distinguishes the current adapter implementation from the broader
capabilities of each model family.

## Current Adapters

| Adapter | Current adapter input mode | Family native multivariate | Family covariates | Probabilistic output | Notes |
|---|---|---|---|---|---|
| `chronos2` | `feature_as_item_univariate` | `yes_direct_pipeline` | `yes_direct_pipeline` | `quantile` | Current adapter uses AutoGluon panel path, not direct pipeline. |
| `timesfm` | `feature_as_item_univariate` | `not_current_hf_route` | `xreg_repo_route_not_current_hf_adapter` | `quantile` | HF adapter uses univariate `past_values` list. |
| `moirai2` | `feature_as_item_univariate` | `no` | `no` | `quantile` | Moirai2 treats multivariate data as independent univariate tasks. |

## Planned Adapters

| Adapter | Planned input mode | Why |
|---|---|---|
| `toto2` | `native_multivariate` | Official API uses `target[B,V,T]` and outputs `quantiles[Q,B,V,H]`. |
| `chronos2_direct_covariate` | `target_with_covariates` | Chronos2 direct pipeline supports target/covariate-informed paths. |
| `timemoe` | `point_only_feature_as_item` | Current public API is generate-style point forecasting; covariates are not current stable support. |
| `ttm_r3` | TBD | Requires point-vs-quantile contract review. |
