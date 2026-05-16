# Reviewer Guide

TSFM-Harness is a small adapter harness for zero-shot time-series foundation models.
This file is the shortest path for a 10-15 minute code review.

## 10-minute review path

Read these files in order:

1. `README.md`
2. `src/tsfm_lab/core/contracts.py`
3. `src/tsfm_lab/core/result.py`
4. `src/tsfm_lab/core/registry.py`
5. `src/tsfm_lab/core/metadata.py`
6. `src/tsfm_lab/adapters/_common.py`
7. One adapter example: `src/tsfm_lab/adapters/timesfm_transformers.py`
8. `src/tsfm_lab/benchmark/reference.py`
9. `results/fake_holdout_reference.json`
10. `scripts/validate_reference_results.py`

Optional follow-up:

- `docs/developer_guide.md`
- `docs/model_capability_matrix.md`
- `docs/envs.md`

## Core contract

```text
X[T,F] -> ForecastResult(mean[H,F], quantiles[Q,H,F])
```

The public API stays small:

```python
forecast_zero_shot(X, pred_len, quantiles, model_name)
```

## Current backend modes

| Backend | Adapter input mode | Native multivariate used? |
|---|---|---|
| `chronos2` | `feature_as_item_univariate` | no |
| `chronos2_direct` | `native_multivariate` | yes |
| `timesfm` | `feature_as_item_univariate` | no |
| `moirai2` | `feature_as_item_univariate` | no |
| `toto2` | `native_multivariate` | yes |

For details on why native multivariate backends such as `toto2` and
`chronos2_direct` are not directly comparable to feature-as-item backends as a
pure leaderboard entry, see `docs/native_multivariate_notes.md`.

## What to verify

### 1. Public API is small

The main user path is:

```python
forecast_zero_shot(X, pred_len, quantiles, model_name)
```

Backend-specific configuration should stay inside adapters and backend docs.

### 2. Backend dependencies are lazy

Heavy dependencies should only be imported inside adapter runtime paths, not from
`tsfm_lab.__init__` or core modules.

### 3. Backend outputs are normalized

Every adapter must return:

```text
ForecastResult.mean      [H,F]
ForecastResult.quantiles [Q,H,F]
```

Backend-native objects such as AutoGluon frames, Transformers tensors, or GluonTS
forecast objects should not leak into the public API.

### 4. Metadata is standardized

Every adapter result should include:

```text
adapter_input_mode
input_contract
native_multivariate_mode
model_family
current_adapter_variant
```

Metadata is built with `make_adapter_metadata(...)`.

### 5. Reference results are machine-checkable

Run:

```bash
python scripts/validate_reference_results.py
```

This checks result fields, metrics ranges, capability metadata, result-file
existence, and whether the generated summary is stale.

### 6. Scripts are thin wrappers

Benchmark registry logic lives in `src/tsfm_lab/benchmark/reference.py`.
The CLI files under `scripts/` should stay small and should not become a second
source of truth for contracts or schema validation.

## What this project is not

- Not a production forecasting system.
- Not a real-world model-quality leaderboard.
- Not evidence that synthetic fake-data metrics imply real-world superiority.
- Not a single-environment install for all backends; backend environments are isolated.
