# TSFM-Harness

A clean adapter and benchmark harness for zero-shot time-series foundation models.

```text
Input:  X[T, F]
Output: ForecastResult(mean[H, F], quantiles[Q, H, F])
```

TSFM-Harness is an adapter sanity benchmark harness. It is not a production
forecasting system and not a model-quality leaderboard.

## Supported backends

Current backends are validated in separate Python environments.

| Backend | Model family | Adapter input mode | Family native MV | Status |
|---|---|---|---|---|
| `chronos2` | Chronos-2 via AutoGluon | `feature_as_item_univariate` | `yes_direct_pipeline` | validated |
| `chronos2_direct` | Chronos2 direct tensor multivariate | `native_multivariate` | `yes` | validated |
| `timesfm` | TimesFM 2.5 via HF Transformers | `feature_as_item_univariate` | `not_current_hf_route` | validated |
| `moirai2` | Moirai2-small via Uni2TS + GluonTS | `feature_as_item_univariate` | `no` | validated |
| `toto2` | Toto2-4m native multivariate | `native_multivariate` | `yes` | validated |

Planned:

| Backend | Adapter input mode | Purpose |
|---|---|---|
| `chronos2_direct_covariate` | `target_with_covariates` | first covariate-informed backend variant |

For the feature-as-item backends, each feature column is treated as one
independent univariate series. `toto2` and `chronos2_direct` preserve the whole
`X[T,F]` matrix as a native multivariate input.

`toto2` uses a dedicated `zero-toto2` environment and a pinned Git dependency in
[`constraints/toto2.txt`](constraints/toto2.txt).

`chronos2_direct` uses the Chronos2 tensor/list API and does not use covariates
or `predict_df`.

See
[`docs/native_multivariate_notes.md`](docs/native_multivariate_notes.md) for how
to interpret feature-as-item versus native-multivariate results.

## Quickstart

Install the core package and exactly one backend extra in a backend-specific
environment. See [`docs/envs.md`](docs/envs.md) for validated environments.

```bash
pip install -e .
pip install -e ".[chronos2]"
```

Run a simple forecast:

```python
from tsfm_lab import make_fake_X, forecast_zero_shot

X = make_fake_X(T=512, F=6, seed=42)

result = forecast_zero_shot(
    X=X,
    pred_len=48,
    quantiles=[0.1, 0.5, 0.9],
    model_name="chronos2",
)

print(result.mean.shape)       # (48, 6)
print(result.quantiles.shape)  # (3, 48, 6)
print(result.metadata["adapter_input_mode"])
```

## Reference benchmark

Generate and validate the frozen fake-holdout summary:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
```

Read:

- [`results/summary_fake_holdout.md`](results/summary_fake_holdout.md)
- [`results/fake_holdout_reference.json`](results/fake_holdout_reference.json)

Interpret these as adapter sanity diagnostics only.

## Validation utilities

Check backend environment health in the corresponding backend environment:

```bash
python scripts/check_backend_env.py --backend chronos2
python scripts/check_backend_env.py --backend chronos2_direct
python scripts/check_backend_env.py --backend timesfm
python scripts/check_backend_env.py --backend moirai2
python scripts/check_backend_env.py --backend toto2
```

Run core checks:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
pytest
ruff check .
```

## Where to start

| Goal | Read this |
|---|---|
| 10-15 minute code review | [`REVIEWER_GUIDE.md`](REVIEWER_GUIDE.md) |
| Documentation map | [`docs/index.md`](docs/index.md) |
| Architecture and backend contract | [`docs/developer_guide.md`](docs/developer_guide.md) |
| Backend environments | [`docs/envs.md`](docs/envs.md) |
| Native multivariate interpretation | [`docs/native_multivariate_notes.md`](docs/native_multivariate_notes.md) |
| Model-family capability matrix | [`docs/model_capability_matrix.md`](docs/model_capability_matrix.md) |
| Frozen benchmark summary | [`results/summary_fake_holdout.md`](results/summary_fake_holdout.md) |

## Repository hygiene

This cleanup version keeps the public API stable while moving shared contracts
and benchmark governance into package code:

- `src/tsfm_lab/core/contracts.py`: adapter modes, metadata keys, reference schema constants.
- `src/tsfm_lab/adapters/_common.py`: common input preparation and result construction.
- `src/tsfm_lab/benchmark/reference.py`: fake-holdout registry loading, summary generation, and validation.
- `scripts/`: thin CLI wrappers only.
- `constraints/`: backend-specific constraints and install hints.
- `.github/workflows/ci.yml`: core unit tests, reference validation, and lint gate.

The backend behavior and public `forecast_zero_shot(...)` API are unchanged.
