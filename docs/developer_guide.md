# Developer Guide

This guide compresses the project architecture, backend contract, and backend-addition workflow into one maintenance document.

## 1. Public contract

Every backend receives the same public input shape:

```text
X: [T, F]
```

Every backend returns `ForecastResult`:

```text
ForecastResult.point:     [H, F]
ForecastResult.mean:      [H, F] legacy alias for point
ForecastResult.quantiles: [Q, H, F]
```

Backend-specific objects must not leak into the public API. `ForecastResult.mean` is retained for backward compatibility, but adapter authors must set `metadata["point_forecast_source"]` because some backends expose q0.5/median instead of a statistical expectation.

## 2. Adapter input modes

`adapter_input_mode` describes how the current adapter implementation interprets `X[T,F]`.

| Mode | Meaning | Example |
|---|---|---|
| `feature_as_item_univariate` | Each feature column is one independent univariate series. | current `chronos2`, `timesfm`, `moirai2` |
| `native_multivariate` | The whole matrix is consumed as one `[T,F]` object. For learned TSFM backends, this usually means one multivariate target; for non-trained baselines, it only means the rule preserves the full public shape. | current `toto2`, `chronos2_direct`; baseline controls as full-shape rules |
| `target_with_covariates` | Target columns and covariate columns are separated. | planned `chronos2_direct_covariate` |
| `api_multiseries` | External API backend accepting multiple series. | future API backend |
| `point_only_feature_as_item` | Feature-as-item backend with point forecasts only. | possible `timemoe` variant |

## 3. Model-family capabilities

`model_family_capabilities` describes what the model family may support, independently of what the current adapter exposes.

Required fields in the reference registry:

```json
{
  "native_multivariate": "...",
  "covariates": "...",
  "probabilistic": "...",
  "current_adapter_uses_family_capability": {
    "native_multivariate": false,
    "covariates": false
  },
  "notes": "..."
}
```

This distinction matters. Chronos-2 has direct multivariate/covariate paths, while the current `chronos2` adapter uses the AutoGluon feature-as-item route. Moirai2 treats multivariate data as independent univariate tasks.

Baseline controls are a special case: they may report `adapter_input_mode="native_multivariate"` because they consume and return the full `X[T,F]` shape, but their `model_family_capabilities["native_multivariate"]` value must make clear that they are rule-based and do not learn cross-feature interactions.

## 4. Runtime metadata contract

Every adapter result should include these core metadata fields:

```text
backend
model_id
adapter_input_mode
input_contract
uses_future_covariates
native_multivariate_mode
model_family
current_adapter_variant
point_forecast_source
```

Use `tsfm_lab.core.metadata.make_adapter_metadata(...)` through `tsfm_lab.adapters._common.build_adapter_result(...)` to build this consistently. Use `point_forecast_source="backend_mean"` only when the backend exposes a true point/mean forecast; use values such as `q0.5_median` or `forecast.quantile(0.5)` when the central forecast is median-derived.
Shared contract constants live in `tsfm_lab.core.contracts`; do not duplicate
adapter-mode or reference-schema constants inside scripts.

## 5. Project layers

```text
Public API layer       -> forecast_zero_shot(...)
Adapter layer          -> src/tsfm_lab/adapters/ + adapters/_common.py
Benchmark layer        -> src/tsfm_lab/benchmark/reference.py + results/fake_holdout_reference.json
Governance layer       -> contracts, envs, capability matrix, validators, release checklist
```

## 6. Adding a backend

Follow this sequence:

1. Choose `adapter_input_mode`.
2. Write `docs/adapters/<backend>_adapter_plan.md` for active work.
3. Write `scripts/backend_diagnostics/check_<backend>.py` to verify imports, loading, input shape, output shape, and quantile/sample availability.
4. Reuse `tsfm_lab.adapters._common.prepare_forecast_input(...)` and `build_adapter_result(...)` unless the backend truly needs a different contract.
5. Write converter tests first; unit tests must not download real models.
6. Implement `src/tsfm_lab/adapters/<backend>.py` and return `ForecastResult`.
7. Register the backend in `src/tsfm_lab/core/registry.py`.
8. Add `examples/<N>_quickstart_<backend>.py`.
9. Run fake holdout:

```bash
python scripts/run_fake_holdout.py --model <backend> --T 600 --F 6 --H 48 --seed 42
```

10. Update `results/fake_holdout_reference.json`.
11. Regenerate and validate:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
```

12. Update `docs/envs.md`, `docs/model_capability_matrix.md`, and README when needed.

## 7. Reference result policy

Every frozen benchmark entry must include:

```text
adapter_input_mode
model_family_capabilities
environment
validated_versions
metrics
result_file
status
```

The fake holdout benchmark is an adapter sanity check, not a general model leaderboard. The validator checks committed result Markdown files, optional `results/runs/*.json` artifacts if present, and documented backend environment/version evidence.
