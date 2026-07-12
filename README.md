# TSFM-Harness

Small benchmark wrapper for zero-shot time-series foundation model routes.

The minimal user-facing interface is:

```python
point_forecast, quantile_forecasts = forecast_values(
    X,
    quantiles,
    pred_len,
    model_name="last_value",
)
```

where `X` is a matrix-shaped time series:

```text
X[T, F]
```

and the returned arrays have shapes:

```text
point_forecast[H, F]
quantile_forecasts[Q, H, F]
```

This matches the original benchmark requirement: generate a fake `Timestep x
Feature` matrix, pass it through a clean forecasting wrapper, and return the
forecast values. The current package keeps a richer internal result object for
adapter debugging and backend metadata, but the minimal path starts with the
plain array-returning wrapper above.

## Current Scope

This is a v0.7.0 discussion/review version, not a real-data leaderboard.

It currently includes:

- one minimal wrapper: `forecast_values(X, quantiles, pred_len, model_name=...)`
- one adapter wrapper: `forecast_zero_shot(X, quantiles, pred_len, model_name=...)`
- synthetic `X[T, F]` generation for smoke/reference checks
- three non-trained baseline controls: `last_value`, `seasonal_naive`, `moving_average`
- five zero-shot TSFM adapter routes: `chronos2`, `chronos2_direct`, `timesfm`, `moirai2`, `toto2`
- one machine-readable synthetic reference plus a generated summary
- backend-specific environment notes and quickstart examples

It does not yet include:

- real battery/SOH datasets
- rolling-origin real-data evaluation
- learned baselines such as MLP, DLinear, NLinear, or TiDE-like models
- one combined Python environment for all TSFM backends

Those are protocol decisions for later stages.

## Minimal Path

Start here if you only want to check the requested wrapper shape and output
arrays. This path does not install any heavy TSFM backend.

```bash
python -m pip install -e .
python examples/00_minimal_battery_like_forecast.py
```

Expected shapes:

```text
X shape: (512, 6)
point forecast shape: (24, 6)
quantile forecasts shape: (3, 24, 6)
```

The example calls the package-level minimal wrapper:

```python
from tsfm_lab import forecast_values, make_fake_X

X = make_fake_X(T=512, F=6, seed=42)

point_forecast, quantile_forecasts = forecast_values(
    X=X,
    quantiles=[0.1, 0.5, 0.9],
    pred_len=24,
    model_name="last_value",
)
```

This example chooses the lightweight `last_value` baseline route so it can run
in the core environment. To try a foundation-model route, install that backend
environment and use the adapter-level API:

```python
from tsfm_lab import forecast_zero_shot

result = forecast_zero_shot(
    X=X,
    quantiles=[0.1, 0.5, 0.9],
    pred_len=24,
    model_name="chronos2_direct",
)

point_forecast = result.point
quantile_forecasts = result.quantiles
```

## Interfaces

### Minimal value interface

Use this when you only need forecast arrays:

```python
forecast_values(X, quantiles, pred_len, model_name=...)
```

Inputs:

| Argument | Meaning |
|---|---|
| `X` | numeric time-series matrix with shape `[T, F]` |
| `quantiles` | requested quantile levels, e.g. `[0.1, 0.5, 0.9]` |
| `pred_len` | forecast horizon `H` |
| `model_name` | explicit backend or baseline route, e.g. `"last_value"` |

Outputs:

| Returned value | Shape | Meaning |
|---|---|---|
| `point_forecast` | `[H, F]` | point forecast values |
| `quantile_forecasts` | `[Q, H, F]` | quantile forecast values in the same feature order as `X` |

### Adapter/debug interface

Use this when you want to choose a backend route and inspect adapter metadata:

```python
forecast_zero_shot(X, quantiles, pred_len, model_name, **forecaster_kwargs)
```

It returns a `ForecastResult`:

| Field | Shape | Meaning |
|---|---|---|
| `result.point` | `[H, F]` | canonical point forecast |
| `result.quantiles` | `[Q, H, F]` | quantile forecasts in the same feature order as `X` |
| `result.point_kind` | enum | semantic source of the point forecast |
| `result.semantics` | object | input layout, cross-feature behavior, uncertainty source |
| `result.metadata` | `dict` | backend route and runtime provenance |

Inspect `result.point_kind` before interpreting the point forecast as a
statistical mean or median.

### Explicit runtime assumptions

Routes that construct a regular calendar index (`chronos2` and `moirai2`)
require an explicit pandas-compatible `freq` adapter argument. The harness does
not silently reinterpret every row as hourly data.

```python
result = forecast_zero_shot(
    X=X,
    quantiles=[0.1, 0.5, 0.9],
    pred_len=24,
    model_name="moirai2",
    freq="h",
)
```

Toto2 uses strict patch alignment by default. A non-aligned context fails unless
the caller explicitly chooses `context_alignment_policy="trim_left"`. Only
`dtype="float32"` is currently claimed; low-precision modes require a real
checkpoint verification before they are enabled. Missing-value mode is not
exposed because the public `X[L,F]` contract currently rejects NaN/Inf.

## Backend Environments

The core package and baseline controls can run in one lightweight environment.
TSFM backends should be installed in separate environments because their package
versions conflict. Do not install all backend extras into one environment unless
that combined environment has been separately reproduced and recorded.

General backend workflow:

```bash
python -m pip install -e .
python -m pip install -r constraints/<backend>.txt
python scripts/check_backend_env.py --backend <backend>
python examples/<backend_quickstart>.py
```

Backend-specific commands:

The commands below are quick-start anchors. See `docs/envs.md` for recorded compatibility profiles and backend-specific notes.

| Adapter route | Install in a dedicated environment | Environment check | Quickstart |
|---|---|---|---|
| `chronos2` | `python -m pip install -e .` then `python -m pip install -r constraints/chronos2.txt` | `python scripts/check_backend_env.py --backend chronos2` | `python examples/00_quickstart_chronos2.py` |
| `chronos2_direct` | `python -m pip install -e .` then `python -m pip install -r constraints/chronos2_direct.txt` | `python scripts/check_backend_env.py --backend chronos2_direct` | `python examples/05_quickstart_chronos2_direct.py` |
| `timesfm` | `python -m pip install -e .` then `python -m pip install -r constraints/timesfm25.txt` | `python scripts/check_backend_env.py --backend timesfm` | `python examples/02_quickstart_timesfm.py` |
| `moirai2` | `python -m pip install -e .` then `python -m pip install -r constraints/moirai2.txt` | `python scripts/check_backend_env.py --backend moirai2` | `python examples/03_quickstart_moirai2.py` |
| `toto2` | `python -m pip install -e .` then `python -m pip install -r constraints/toto2.txt` | `python scripts/check_backend_env.py --backend toto2` | `python examples/04_quickstart_toto2.py` |

More environment details, recorded compatibility profiles, and backend notes are in
[`docs/envs.md`](docs/envs.md). Constraint files are install anchors for the
recorded backend environments, not a promise that all backends can coexist.

## Supported Adapter Routes

Current entries are adapter routes, not necessarily distinct model families. For
example, `chronos2` and `chronos2_direct` are two Chronos-2 family routes:
AutoGluon panel adaptation versus direct tensor adaptation.

| Adapter route | Family / control | Current contract role | Current status |
|---|---|---|---|
| `last_value` | Classical baseline | `joint_matrix` + `rule_independent` | synthetic reference recorded |
| `seasonal_naive` | Classical baseline | `joint_matrix` + `rule_independent` | synthetic reference recorded |
| `moving_average` | Classical baseline | `joint_matrix` + `rule_independent` | synthetic reference recorded |
| `chronos2` | Chronos-2 AutoGluon route | `feature_as_item` + `shared_model_independent` | synthetic reference recorded |
| `chronos2_direct` | Chronos-2 direct route | `joint_matrix` + `learned_joint` | synthetic reference recorded |
| `timesfm` | TimesFM 2.5 HF route | `feature_as_item` + `shared_model_independent` | synthetic reference recorded |
| `moirai2` | Moirai2-small Uni2TS/GluonTS route | `feature_as_item` + `shared_model_independent` | synthetic reference recorded |
| `toto2` | Toto2-4m route | `joint_matrix` + `learned_joint` | synthetic reference recorded |

Feature-as-item adapters treat each feature column as one independent
univariate series and then reconstruct `[H, F]`. Learned joint adapters preserve
the whole `X[T, F]` matrix as one model input. Baseline controls also preserve
the full shape, but their cross-feature semantics are `rule_independent`.

Detailed capability notes live in
[`docs/model_capability_matrix.md`](docs/model_capability_matrix.md) and
[`docs/forecast_semantics.md`](docs/forecast_semantics.md).

## Baseline Controls

These baselines are included to keep the metric pipeline grounded in simple
controls. They are not learned baselines.

| Baseline | Point forecast | Quantile policy | Purpose |
|---|---|---|---|
| `last_value` | repeat the latest row | one-step residual quantiles | persistence floor |
| `seasonal_naive` | repeat the latest seasonal cycle, default period `24` | seasonal-lag residual quantiles | seasonality floor |
| `moving_average` | repeat the latest rolling-window mean, default window `24` | rolling-mean residual quantiles | smoothing / mean-reversion floor |

MLP, DLinear, NLinear, TiDE-like models, and battery/SOH-specific baselines need
a real-data training/evaluation protocol and are intentionally not part of
v0.7.0.

## Fake-Holdout Reference Artifacts

The fake-holdout JSON is a regression/sanity record for adapter wiring, metric
computation, and route semantics. The Markdown summary is generated from that
JSON. Neither artifact is runtime-reproducibility evidence or evidence of
real-world model superiority.

Generate and validate the frozen summary:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
```

Read:

- [`results/summary_fake_holdout.md`](results/summary_fake_holdout.md)
- [`results/fake_holdout_reference.json`](results/fake_holdout_reference.json)

## Real Backend Evidence

Real package/checkpoint claims are separate from the synthetic registry. Run a
backend smoke in its dedicated environment:

```bash
python scripts/check_backend_env.py --backend chronos2_direct
python scripts/run_backend_smoke.py \
  --model chronos2_direct --device cpu \
  --context-length 64 --features 2 --horizon 4 \
  --clean-environment
```

The command writes a machine-readable manifest under `evidence/runs/`. Only
reviewed manifests should be copied to `evidence/accepted/`. See
[`docs/REAL_BACKEND_VERIFICATION.md`](docs/REAL_BACKEND_VERIFICATION.md).

## Development Checks

Install dev dependencies and run the core checks:

```bash
python -m pip install -e ".[dev]"
pytest -q
python scripts/validate_reference_results.py
python scripts/validate_evidence.py
ruff check .
```

For local source-tree execution without editable install, use:

```bash
PYTHONPATH=src python -m pytest -q
PYTHONPATH=src python scripts/validate_reference_results.py
```

Build a clean release zip:

```bash
python scripts/make_release_zip.py --output ../TSFM-Harness_release.zip
```

The release packager excludes caches, bytecode, temporary outputs, and
`results/runs/`.

## Repository Map

| Path | Role |
|---|---|
| `src/tsfm_lab/core/` | public contract, validation, metadata keys, registry |
| `src/tsfm_lab/adapters/` | baseline controls and TSFM backend adapters |
| `src/tsfm_lab/data/fake.py` | synthetic `X[T, F]` generator for reference checks |
| `src/tsfm_lab/evaluation/` | MAE/RMSE/pinball/coverage diagnostics |
| `src/tsfm_lab/benchmark/` | synthetic reference loading, summary generation, validation |
| `examples/` | minimal wrapper and backend quickstarts |
| `constraints/` | backend-specific install anchors |
| `scripts/` | thin command-line wrappers for checks and reference generation |
| `results/` | synthetic JSON source of truth and generated summary |
| `evidence/` | reviewed real-backend runtime manifests |
| `docs/` | environment matrix, capability notes, developer guide |
| `tests/` | unit and reference tests |

## Where To Start

| Goal | Read/run this |
|---|---|
| Verify the minimal wrapper | `python examples/00_minimal_battery_like_forecast.py` |
| 10-15 minute code review | [`REVIEWER_GUIDE.md`](REVIEWER_GUIDE.md) |
| Understand backend environments | [`docs/envs.md`](docs/envs.md) |
| Understand adapter capability differences | [`docs/model_capability_matrix.md`](docs/model_capability_matrix.md) |
| Understand forecast semantics | [`docs/forecast_semantics.md`](docs/forecast_semantics.md) |
| Inspect frozen reference output | [`results/summary_fake_holdout.md`](results/summary_fake_holdout.md) |
