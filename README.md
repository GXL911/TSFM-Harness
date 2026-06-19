# TSFM-Harness

Adapter and reference harness for zero-shot time-series foundation model routes.

The current package takes a matrix-shaped time series,

```text
X[T, F]
```

and returns one normalized forecast result:

```text
ForecastResult(point[H, F], mean[H, F] legacy alias, quantiles[Q, H, F], metadata)
```

The main purpose of this release is to keep the forecasting interface, adapter
metadata, and reference checks consistent while different backends are plugged in.

## Current Scope

This is a v0.6.3 discussion/review version, not a real-data leaderboard.

It currently includes:

- one public wrapper: `forecast_zero_shot(X, quantiles, pred_len, model_name=...)`
- synthetic `X[T, F]` generation for smoke/reference checks
- three non-trained baseline controls: `last_value`, `seasonal_naive`, `moving_average`
- five zero-shot TSFM adapter routes: `chronos2`, `chronos2_direct`, `timesfm`, `moirai2`, `toto2`
- frozen fake-holdout reference artifacts and a validator
- backend-specific environment notes and quickstart examples

It does not yet include:

- real battery/SOH datasets
- rolling-origin real-data evaluation
- learned baselines such as MLP, DLinear, NLinear, or TiDE-like models
- one combined Python environment for all TSFM backends

Those are protocol decisions for later stages.

## Minimal Path

Start here if you only want to check the wrapper shape and output contract. This
path does not install any heavy TSFM backend.

```bash
python -m pip install -e .
python examples/00_minimal_battery_like_forecast.py
```

Expected shapes:

```text
X shape: (512, 6)
point shape: (24, 6)
quantiles shape: (3, 24, 6)
```

The example contains a thin wrapper with the original requested interface:

```python
from tsfm_lab import make_fake_X, forecast_zero_shot


def forecast(X, quantiles, pred_len):
    result = forecast_zero_shot(
        X=X,
        quantiles=quantiles,
        pred_len=pred_len,
        model_name="seasonal_naive",  # core baseline; no TSFM extra required
    )
    return result.point, result.quantiles


X = make_fake_X(T=512, F=6, seed=42)
point, quantiles = forecast(X, quantiles=[0.1, 0.5, 0.9], pred_len=24)
```

To try a foundation-model route later, install that backend environment and
change only `model_name`, for example:

```python
result = forecast_zero_shot(
    X=X,
    quantiles=[0.1, 0.5, 0.9],
    pred_len=24,
    model_name="chronos2_direct",
)
```

## Public Forecast Contract

The public wrapper is:

```python
forecast_zero_shot(X, quantiles, pred_len, model_name, **forecaster_kwargs)
```

Inputs:

| Argument | Meaning |
|---|---|
| `X` | numeric time-series matrix with shape `[T, F]` |
| `quantiles` | requested quantile levels, e.g. `[0.1, 0.5, 0.9]` |
| `pred_len` | forecast horizon `H` |
| `model_name` | registered route such as `seasonal_naive`, `chronos2_direct`, or `toto2` |
| `**forecaster_kwargs` | adapter-specific settings, e.g. `seasonal_period=24` |

Output:

| Field | Shape | Meaning |
|---|---|---|
| `result.point` | `[H, F]` | canonical point forecast |
| `result.mean` | `[H, F]` | legacy alias for `point`; kept for compatibility |
| `result.quantiles` | `[Q, H, F]` | quantile forecasts in the same feature order as `X` |
| `result.metadata` | `dict` | backend route, input mode, point-source semantics, version notes |

Use `result.point` in new code. Inspect
`result.metadata["point_forecast_source"]` before interpreting the point forecast
as a statistical mean or median.

## Backend Environments

The core package and baseline controls can run in one lightweight environment.
TSFM backends should be installed in separate environments because their package
versions conflict. Do not install all backend extras into one environment unless
that combined environment has been explicitly validated.

General backend workflow:

```bash
python -m pip install -e .
python -m pip install -r constraints/<backend>.txt
python scripts/check_backend_env.py --backend <backend>
python examples/<backend_quickstart>.py
```

Backend-specific commands:

| Adapter route | Install in a dedicated environment | Environment check | Quickstart |
|---|---|---|---|
| `chronos2` | `python -m pip install -e .` then `python -m pip install -r constraints/chronos2.txt` | `python scripts/check_backend_env.py --backend chronos2` | `python examples/00_quickstart_chronos2.py` |
| `chronos2_direct` | `python -m pip install -e .` then `python -m pip install -r constraints/chronos2_direct.txt` | `python scripts/check_backend_env.py --backend chronos2_direct` | `python examples/05_quickstart_chronos2_direct.py` |
| `timesfm` | `python -m pip install -e .` then `python -m pip install -r constraints/timesfm25.txt` | `python scripts/check_backend_env.py --backend timesfm` | `python examples/02_quickstart_timesfm.py` |
| `moirai2` | `python -m pip install -e .` then `python -m pip install -r constraints/moirai2.txt` | `python scripts/check_backend_env.py --backend moirai2` | `python examples/03_quickstart_moirai2.py` |
| `toto2` | `python -m pip install -e .` then `python -m pip install -r constraints/toto2.txt` | `python scripts/check_backend_env.py --backend toto2` | `python examples/04_quickstart_toto2.py` |

More environment details, validated package versions, and backend notes are in
[`docs/envs.md`](docs/envs.md). Constraint files are install anchors for the
recorded backend environments, not a promise that all backends can coexist.

## Supported Adapter Routes

Current entries are adapter routes, not necessarily distinct model families. For
example, `chronos2` and `chronos2_direct` are two Chronos-2 family routes:
AutoGluon panel adaptation versus direct tensor adaptation.

| Adapter route | Family / control | Current contract role | Status |
|---|---|---|---|
| `last_value` | Classical baseline | full-shape rule control (`metadata.adapter_input_mode=native_multivariate`) | validated |
| `seasonal_naive` | Classical baseline | full-shape rule control (`metadata.adapter_input_mode=native_multivariate`) | validated |
| `moving_average` | Classical baseline | full-shape rule control (`metadata.adapter_input_mode=native_multivariate`) | validated |
| `chronos2` | Chronos-2 AutoGluon route | feature-as-item univariate adapter | validated |
| `chronos2_direct` | Chronos-2 direct route | native multivariate tensor adapter | validated |
| `timesfm` | TimesFM 2.5 HF route | feature-as-item univariate adapter | validated |
| `moirai2` | Moirai2-small Uni2TS/GluonTS route | feature-as-item univariate adapter | validated |
| `toto2` | Toto2-4m route | native multivariate tensor adapter | validated |

Feature-as-item adapters treat each feature column as one independent univariate
series and then reconstruct `[H, F]`. Native multivariate TSFM adapters preserve
the whole `X[T, F]` matrix as one model input. Baseline controls also preserve
the full shape, but they are rule-based controls and do not learn cross-feature
interactions.

Detailed capability notes live in
[`docs/model_capability_matrix.md`](docs/model_capability_matrix.md) and
[`docs/native_multivariate_notes.md`](docs/native_multivariate_notes.md).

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
v0.6.3.

## Fake-Holdout Reference Artifacts

The fake-holdout artifacts are regression/sanity checks for adapter wiring,
metric computation, metadata, and report generation. They are not evidence of
real-world model superiority.

Generate and validate the frozen summary:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
```

Read:

- [`results/summary_fake_holdout.md`](results/summary_fake_holdout.md)
- [`results/fake_holdout_reference.json`](results/fake_holdout_reference.json)

## Development Checks

Install dev dependencies and run the core checks:

```bash
python -m pip install -e ".[dev]"
pytest -q
python scripts/validate_reference_results.py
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
| `src/tsfm_lab/benchmark/` | fake-holdout reference loading, summary generation, validation |
| `examples/` | minimal wrapper and backend quickstarts |
| `constraints/` | backend-specific install anchors |
| `scripts/` | thin command-line wrappers for checks and reference generation |
| `results/` | frozen fake-holdout reference artifacts |
| `docs/` | environment matrix, capability notes, developer guide |
| `tests/` | unit and reference tests |

## Where To Start

| Goal | Read/run this |
|---|---|
| Verify the minimal wrapper | `python examples/00_minimal_battery_like_forecast.py` |
| 10-15 minute code review | [`REVIEWER_GUIDE.md`](REVIEWER_GUIDE.md) |
| Understand backend environments | [`docs/envs.md`](docs/envs.md) |
| Understand adapter capability differences | [`docs/model_capability_matrix.md`](docs/model_capability_matrix.md) |
| Understand native multivariate wording | [`docs/native_multivariate_notes.md`](docs/native_multivariate_notes.md) |
| Inspect frozen reference output | [`results/summary_fake_holdout.md`](results/summary_fake_holdout.md) |
