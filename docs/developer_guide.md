# Developer Guide

This guide compresses the project architecture, forecast contract, and backend-addition workflow into one maintenance document.

## 1. Public Contract

Every backend receives the same public input shape:

```text
X: [T, F]
```

Every backend returns `ForecastResult`:

```text
ForecastResult.point:     [H, F]
ForecastResult.quantiles: [Q, H, F]
ForecastResult.point_kind: semantic source of point
ForecastResult.semantics: input layout, cross-feature semantics, uncertainty source, future-covariate usage
```

Backend-specific objects must not leak into the public API. Adapter authors must set `ForecastResult.point_kind` and `ForecastResult.semantics` because point forecasts, input layout, cross-feature behavior, and uncertainty sources differ across routes.

## 2. Forecast Semantics

`ForecastSemantics` is the single runtime taxonomy for adapter behavior.

Required fields:

```text
input_layout
cross_feature_semantics
uncertainty_source
uses_future_covariates
```

Allowed `input_layout` values:

```text
joint_matrix
feature_as_item
target_with_covariates
api_multiseries
```

Allowed `cross_feature_semantics` values:

```text
learned_joint
shared_model_independent
rule_independent
unknown
```

Allowed `uncertainty_source` values:

```text
native_quantiles
native_distribution
empirical_residual_quantiles
point_only
```

Current mapping:

| Route | Input layout | Cross-feature semantics | Uncertainty source |
|---|---|---|---|
| `last_value` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `seasonal_naive` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `moving_average` | `joint_matrix` | `rule_independent` | `empirical_residual_quantiles` |
| `chronos2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `chronos2_direct` | `joint_matrix` | `learned_joint` | `native_quantiles` |
| `timesfm` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `moirai2` | `feature_as_item` | `shared_model_independent` | `native_quantiles` |
| `toto2` | `joint_matrix` | `learned_joint` | `native_quantiles` |

Baseline controls use `joint_matrix` because they consume the whole public matrix shape, but their cross-feature semantics are `rule_independent`; do not describe them as learned joint routes.

## 3. Runtime Metadata Contract

Every adapter result should include these provenance metadata fields:

```text
backend
model_id
input_contract
model_family
current_adapter_variant
```

Device, dtype, version, context, and backend-specific runtime details may also be recorded in metadata. Semantic fields belong in `ForecastResult.semantics`, not metadata.

Use `tsfm_lab.adapters._common.build_adapter_result(...)` to build this consistently.

## 4. Project Layers

```text
Public API layer       -> forecast_zero_shot(...)
Adapter layer          -> src/tsfm_lab/adapters/ + adapters/_common.py
Synthetic diagnostics  -> src/tsfm_lab/benchmark/reference.py + results/fake_holdout_reference.json
Evidence layer         -> runtime manifests, env notes, validators, release checklist
```

## 5. Adding a Backend

Follow this sequence:

1. Choose `ForecastSemantics`.
2. Document route-specific assumptions in the adapter module and relevant docs.
3. Add a real-package checker to `scripts/check_backend_env.py`; use a focused
   `scripts/backend_diagnostics/` probe only when the public package check cannot
   establish a required API or output invariant.
4. Reuse `tsfm_lab.adapters._common.prepare_forecast_input(...)` and
   `build_adapter_result(...)` unless the backend truly needs a different contract.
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

12. Run a real package/checkpoint smoke in an isolated environment and review the generated evidence manifest.
13. Update `docs/envs.md`, docs, and README when needed.

## 6. Synthetic Reference Policy

`results/fake_holdout_reference.json` is the only source of truth for frozen
synthetic diagnostic values. Each row contains route identity, point semantics,
forecast semantics, metrics, and an environment label. It does not contain a
broad `validated` status, duplicated per-model Markdown path, or package-version
claim.

`results/summary_fake_holdout.md` is generated deterministically from the JSON.
The validator checks JSON schema, metric ranges, enum values, and summary
freshness. It does not parse prose or prove checkpoint reproducibility.

Real package imports, checkpoint execution, and clean-environment reproduction
are recorded separately through evidence manifests; see
`docs/REAL_BACKEND_VERIFICATION.md`.


## 7. Runtime Evidence Policy

Unit tests may use fake backend objects to verify converters and guards. They
may not be used to claim package import, checkpoint execution, or clean
environment reproduction.

Use `scripts/run_backend_smoke.py` for real runs. Transient output belongs in
`evidence/runs/`; reviewed passing artifacts may be copied to
`evidence/accepted/`. Run `scripts/validate_evidence.py` in CI and before a
release. See `REAL_BACKEND_VERIFICATION.md` for backend-specific commands.
