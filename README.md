# TSFM-Harness

A clean adapter and benchmark harness for zero-shot time-series foundation models and non-trained classical baseline controls.

```text
Input:  X[T, F]
Output: ForecastResult(point[H, F], mean[H, F] legacy alias, quantiles[Q, H, F])
```

TSFM-Harness is an adapter sanity benchmark harness. Its first job is to make
backend outputs comparable through one small, reviewable forecast contract.

## Status in v0.6.3

This release is a discussion version for reviewing the adapter contract, not a
real-data leaderboard.

It freezes:

- `ForecastResult(point[H, F], mean[H, F] legacy alias, quantiles[Q, H, F])`
- standardized adapter metadata, including `adapter_input_mode` and `point_forecast_source`
- a frozen fake-holdout reference used as a regression check
- three non-trained classical baseline controls

The next useful review question is whether this shared contract is clear enough
before v0.7 adds real-data rolling backtests.

## What this project is not

TSFM-Harness is not:

- a production forecasting system
- a real-world model-quality leaderboard
- evidence that fake-data metrics imply real-world model superiority
- a single Python environment that installs every backend at once
- a supervised learned-baseline benchmark yet

Real datasets, rolling-origin evaluation, and learned baselines are intentionally
out of scope for v0.6.3.

## Minimal quickstart

The shortest path mirrors the original requested wrapper:

```text
X[T, F] + quantiles + pred_len -> forecast values
```

Run the minimal example first. It uses a core baseline by default, so it does
not require any TSFM backend extras.

```bash
pip install -e .
python examples/00_minimal_battery_like_forecast.py
```

The example defines a small `forecast(X, quantiles, pred_len)` wrapper and
returns `point[pred_len, F]` plus `quantiles[Q, pred_len, F]`. To try a TSFM
backend later, install the backend extra and change the example
`MODEL_NAME` to a route such as `chronos2_direct`.

Run the same pattern inline:

```python
from tsfm_lab import make_fake_X, forecast_zero_shot

X = make_fake_X(T=512, F=6, seed=42)

result = forecast_zero_shot(
    X=X,
    pred_len=24,
    quantiles=[0.1, 0.5, 0.9],
    model_name="seasonal_naive",
    seasonal_period=24,
)

print(result.point.shape)      # (24, 6)
print(result.mean.shape)       # (24, 6), legacy alias for point
print(result.quantiles.shape)  # (3, 24, 6)
print(result.metadata["adapter_input_mode"])
print(result.metadata["training_mode"])  # non_trained_rule
print(result.metadata["point_forecast_source"])
```

## Run a TSFM backend

Install exactly one backend extra in a backend-specific environment. See
[`docs/envs.md`](docs/envs.md) for validated environments.

```bash
pip install -e ".[chronos2]"
```

Run the same public contract through a TSFM adapter:

```python
from tsfm_lab import make_fake_X, forecast_zero_shot

X = make_fake_X(T=512, F=6, seed=42)

result = forecast_zero_shot(
    X=X,
    pred_len=24,
    quantiles=[0.1, 0.5, 0.9],
    model_name="chronos2",
)

print(result.point.shape)
print(result.quantiles.shape)
print(result.metadata["adapter_input_mode"])
print(result.metadata["point_forecast_source"])
```

## Supported adapters

Current entries are adapter routes, not necessarily distinct model families.
For example, `chronos2` and `chronos2_direct` are two Chronos-2 family routes:
AutoGluon panel adaptation versus direct tensor adaptation.

| Adapter | Family / control | Current contract role | Status |
|---|---|---|---|
| `last_value` | Classical baseline | full-shape rule control (`metadata.adapter_input_mode=native_multivariate`) | validated |
| `seasonal_naive` | Classical baseline | full-shape rule control (`metadata.adapter_input_mode=native_multivariate`) | validated |
| `moving_average` | Classical baseline | full-shape rule control (`metadata.adapter_input_mode=native_multivariate`) | validated |
| `chronos2` | Chronos-2 AutoGluon route | feature-as-item univariate adapter | validated |
| `chronos2_direct` | Chronos-2 direct route | native multivariate tensor adapter | validated |
| `timesfm` | TimesFM 2.5 HF route | feature-as-item univariate adapter | validated |
| `moirai2` | Moirai2-small Uni2TS/GluonTS route | feature-as-item univariate adapter | validated |
| `toto2` | Toto2-4m | native multivariate tensor adapter | validated |

Planned:

| Adapter | Adapter input mode | Purpose |
|---|---|---|
| `chronos2_direct_covariate` | `target_with_covariates` | first covariate-informed backend variant |

For the feature-as-item adapters, each feature column is treated as one
independent univariate series. `toto2` and `chronos2_direct` preserve the whole
`X[T, F]` matrix as a native multivariate model input. Baseline controls also
preserve the full `X[T, F]` shape, but they are rule-based controls and do not
learn cross-feature interactions.

Detailed capability notes live in
[`docs/model_capability_matrix.md`](docs/model_capability_matrix.md) and
[`docs/native_multivariate_notes.md`](docs/native_multivariate_notes.md).

## Baseline controls

The three baseline controls are intentionally minimal:

| Baseline | Point forecast | Quantile policy | Why it exists |
|---|---|---|---|
| `last_value` | repeat the latest row | one-step residual quantiles | persistence floor |
| `seasonal_naive` | repeat the latest seasonal cycle, default period 24 | seasonal-lag residual quantiles | seasonality floor |
| `moving_average` | repeat the latest rolling-window mean, default window 24 | rolling-mean residual quantiles | smoothing / mean-reversion floor |

They are not learned baselines. MLP, DLinear, NLinear, and TiDE-like baselines
require a future real-data training protocol, so they are planned for a later
benchmark stage rather than v0.6.3.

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
python -m pip install -e ".[dev]"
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

This release keeps the public API stable while moving shared contracts
and benchmark governance into package code:

- `src/tsfm_lab/core/contracts.py`: adapter modes, metadata keys, reference schema constants.
- `src/tsfm_lab/adapters/_common.py`: common input preparation and result construction.
- `src/tsfm_lab/benchmark/reference.py`: fake-holdout registry loading, summary generation, and validation.
- `scripts/`: thin CLI wrappers only.
- `constraints/`: backend-specific constraints and install hints.
- `.github/workflows/ci.yml`: core unit tests, reference validation, and lint gate.
- `scripts/make_release_zip.py`: clean release packager that excludes caches, bytecode, temporary outputs, and `results/runs/`.

The public `forecast_zero_shot(...)` API remains backward-compatible. New code should prefer `result.point` over `result.mean` when it wants the adapter-normalized point forecast, and should inspect `result.metadata["point_forecast_source"]` before interpreting that forecast statistically.
