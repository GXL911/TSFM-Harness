# Model Capability Matrix

This document separates two questions:

1. What does the current adapter route actually do?
2. What broader capabilities may exist elsewhere in the model family or upstream API?

Only the first question is encoded in `ForecastResult.semantics`.

## Current adapter routes

| Adapter | Input layout | Cross-feature semantics | Uncertainty source | Current-route notes |
|---|---|---|---|---|
| `last_value` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` | Repeats the latest observation per feature. |
| `seasonal_naive` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` | Repeats the latest seasonal cycle per feature. |
| `moving_average` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` | Repeats a recent rolling mean per feature. |
| `chronos2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` | AutoGluon panel route; each column becomes one item. |
| `chronos2_direct` | `joint_matrix` | `learned_joint` | `native_quantiles` | Calls the direct tensor quantile route with `inputs=[X.T.copy()]`. |
| `timesfm` | `feature_as_item` | `shared_model_independent` | `native_quantiles` | Current Transformers route receives a list of univariate histories. |
| `moirai2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` | Current Uni2TS/GluonTS route creates one univariate series per feature. |
| `toto2` | `joint_matrix` | `learned_joint` | `native_quantiles` | Uses `target[1,F,L]` and returns quantile channels. |

## Broader family capabilities not exposed by the current route

| Family | Broader capability note | Current harness status |
|---|---|---|
| Chronos-2 | Upstream direct/dataframe APIs may support joint multivariate and covariate-informed workflows. | Only the two explicitly registered routes are characterized here. |
| TimesFM | The wider repository includes covariate/XReg workflows beyond the current Transformers adapter. | Not exposed by the current adapter. |
| Moirai2 | Current harness route deliberately treats columns as independent series. | No joint route is claimed. |
| Toto2 | The broader project may contain training or exogenous-variable workflows. | Current adapter is zero-shot and does not claim them. |

These family notes are research documentation, not executable evidence. A new
route requires its own adapter semantics, tests, and real-backend evidence.
