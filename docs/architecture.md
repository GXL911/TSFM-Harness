# TSFM-Harness Architecture

TSFM-Harness has four layers.

## 1. Public API Layer

All backends receive:

```text
X: [T, F]
```

All backends return:

```text
ForecastResult.mean:      [H, F]
ForecastResult.quantiles: [Q, H, F]
```

## 2. Adapter Layer

Adapters live in:

```text
src/tsfm_lab/adapters/
```

Current adapters:

| Adapter | Backend | Adapter input mode |
|---|---|---|
| `chronos2` | AutoGluon Chronos-2 | `feature_as_item_univariate` |
| `timesfm` | Hugging Face TimesFM 2.5 | `feature_as_item_univariate` |
| `moirai2` | Uni2TS Moirai2 | `feature_as_item_univariate` |

Planned:

| Adapter | Backend | Adapter input mode |
|---|---|---|
| `toto2` | Toto2 | `native_multivariate` |

## 3. Benchmark Layer

Machine-readable reference:

```text
results/fake_holdout_reference.json
```

Generated summary:

```bash
python scripts/collect_results.py
```

Validator:

```bash
python scripts/validate_reference_results.py
```

## 4. Governance Layer

Read:

```text
docs/backend_contract.md
docs/model_capability_matrix.md
docs/envs.md
docs/release_checklist.md
```
