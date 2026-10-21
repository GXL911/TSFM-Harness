# Forecast Semantics

## Purpose

Canonical execution uses `ForecastRequest`; the historical `X[L,F]` matrix API
remains available for compatible target-only inputs. Different backend routes
do not necessarily use the feature dimension or information set in the same way.
`ForecastSemantics` records four orthogonal facts about the current route.

## The four fields

### `input_layout`

How the model-visible inputs are presented to the backend.

- `joint_matrix`: all feature columns remain in one backend request;
- `feature_as_item`: each feature column becomes an independent item/series;
- `target_with_covariates`: named target/past/future inputs, used by `chronos2_direct.forecast_request`;
- `api_multiseries`: reserved for a backend-native multi-series API.

### `cross_feature_semantics`

Whether and how the current route can use relationships across features.

- `learned_joint`: learned computation can communicate across features;
- `shared_model_independent`: the same model is reused, but each feature is
  forecast independently;
- `rule_independent`: a deterministic rule is applied independently per feature;
- `unknown`: the route has not been characterized sufficiently.

### `uncertainty_source`

- `native_quantiles`: the backend returns quantile channels;
- `native_distribution`: quantiles are derived from a backend distribution;
- `empirical_residual_quantiles`: intervals come from historical residuals around
  a rule-based point forecast;
- `point_only`: no probabilistic output is available.

### `uses_future_covariates`

A boolean describing the actual result's adapter path and request, not the
broader model family. The native `chronos2_direct` path sets it from the request's
future-covariate columns. Target-only matrix paths set it to `false`.

## Current mappings

| Adapter | Input layout | Cross-feature semantics | Uncertainty source |
|---|---|---|---|
| `last_value` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `seasonal_naive` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `moving_average` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `chronos2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `chronos2_direct` native request | `target_with_covariates` | `learned_joint` | `native_quantiles`, or `point_only` for an empty quantile request |
| `chronos2_direct` legacy matrix | `joint_matrix` | `learned_joint` | `native_quantiles`, or `point_only` for an empty quantile request |
| `timesfm` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `moirai2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `toto2` | `joint_matrix` | `learned_joint` | `native_quantiles` |

## Important distinction

The following are not equivalent:

```text
receives X[L,F]
learns cross-feature interactions
belongs to a model family that supports multivariate or covariate routes
```

A baseline receives `X[L,F]` but remains `rule_independent`. Conversely, a model
family may support a richer route that the current adapter does not expose.
The current route capability limits are documented in
[model_capability_matrix.md](model_capability_matrix.md); these do not stand in
for broader family capabilities. See [model_extension.md](model_extension.md)
for registration and real-backend validation boundaries.
