# Reviewer Guide

TSFM-Harness is an adapter compatibility and synthetic-diagnostic harness for
zero-shot time-series foundation models plus non-trained classical controls.
It is not yet a real-data model-quality benchmark.

## 10-minute review path

Read these files in order:

1. `README.md`
2. `src/tsfm_lab/api.py`
3. `src/tsfm_lab/core/result.py`
4. `src/tsfm_lab/core/semantics.py`
5. `src/tsfm_lab/core/registry.py`
6. `src/tsfm_lab/adapters/baselines.py`
7. One TSFM adapter, for example `src/tsfm_lab/adapters/timesfm_transformers.py`
8. `results/summary_fake_holdout.md`

For a deeper review, add:

- `src/tsfm_lab/adapters/_common.py`
- `src/tsfm_lab/core/metadata.py`
- `src/tsfm_lab/benchmark/reference.py`
- `results/fake_holdout_reference.json`
- `docs/forecast_semantics.md`
- `docs/model_capability_matrix.md`
- `docs/envs.md`

## Canonical forecast contract

```text
historical context X[L,F]
+ forecast horizon H
+ requested quantiles Q
-> point[H,F]
+ quantiles[Q,H,F]
```

`X` contains only observations before the forecast origin. Every feature column
is currently also an output target. The public contract does not require
`L > H`.

The small value wrapper requires explicit backend selection:

```python
forecast_values(
    X,
    quantiles=[0.1, 0.5, 0.9],
    pred_len=24,
    model_name="last_value",
)
```

The richer adapter interface returns:

```text
ForecastResult.point              [H,F]
ForecastResult.quantiles          [Q,H,F]
ForecastResult.point_kind         statistical meaning of point
ForecastResult.semantics          current route computation semantics
ForecastResult.metadata           backend/runtime provenance
```

## Current route semantics

The following axes are orthogonal:

- `input_layout`: how `X[L,F]` is presented to the backend;
- `cross_feature_semantics`: whether feature interactions are learned;
- `uncertainty_source`: where quantiles or intervals come from;
- `uses_future_covariates`: whether the current route consumes future-known data.

| Adapter | Input layout | Cross-feature semantics | Uncertainty source |
|---|---|---|---|
| `last_value` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `seasonal_naive` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `moving_average` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `chronos2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `chronos2_direct` | `joint_matrix` | `learned_joint` | `native_quantiles` |
| `timesfm` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `moirai2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `toto2` | `joint_matrix` | `learned_joint` | `native_quantiles` |

A `joint_matrix` layout alone does not imply learned cross-feature modeling.
The baseline rows receive the whole matrix but apply independent rules to each
column. See `docs/forecast_semantics.md`.

## What to verify

### 1. Backend dependencies remain lazy

Heavy dependencies must only be imported on backend runtime paths. Importing
`tsfm_lab` and running baseline tests must not require AutoGluon, Chronos,
TimesFM, Uni2TS, Toto2, or Torch.

### 2. Backend outputs are normalized

Backend-native tensors, dataframes, and forecast objects must not leak through
the public result object. Feature order must match the input columns.

### 3. Semantics and provenance stay separate

`ForecastResult.semantics` is machine-checkable and describes the current route.
`ForecastResult.metadata` records provenance such as backend, model ID, route
variant, device, and dtype. Broader model-family capabilities belong in
`docs/model_capability_matrix.md`, not in each result payload.

### 4. Synthetic references are not runtime evidence

Run:

```bash
python scripts/validate_reference_results.py
```

This validates the JSON schema, metric ranges, semantic enums, and generated
summary freshness. It does not prove that a clean environment can install a
backend or reload a checkpoint.

### 5. Real backend claims require real execution

A backend should only be marked as package-imported, checkpoint-smoked, or
clean-environment-reproduced when a machine-readable evidence manifest was
produced by an actual backend run. See `docs/REAL_BACKEND_VERIFICATION.md`.

## What this project is not

- Not a production forecasting service.
- Not a real-data leaderboard.
- Not evidence that synthetic metrics imply real-world superiority.
- Not a single shared dependency environment for all backends.
- Not yet a learned-baseline or rolling-origin research protocol.
