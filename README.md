# TSFM-Harness

A clean adapter and benchmark harness for zero-shot time-series foundation models.

## Current scope

This project currently supports:

- Input: `X`, a NumPy array with shape `[T, F]`
- Output:
  - `mean`: `[H, F]`
  - `quantiles`: `[Q, H, F]`
- Current supported backends:
  - `chronos2`: Chronos-2 via AutoGluon
  - `timesfm`: TimesFM 2.5 via Hugging Face Transformers
  - `moirai2`: Moirai2-small via Uni2TS + GluonTS

Important: these backends currently require separate Python environments.

For the currently implemented backends (`chronos2`, `timesfm`, and `moirai2`),
each feature column is treated as one independent univariate series.

```text
X[:, 0] -> item_id = feature_0
X[:, 1] -> item_id = feature_1
...
X[:, F-1] -> item_id = feature_{F-1}
```

Future backends such as `toto2` may use native multivariate mode, where the
whole `X[T,F]` matrix is passed as one multivariate target.

## Known limitations

This v0 is intentionally narrow.

- Current implemented backends use `feature_as_item_univariate` mode.
- Native multivariate backends are planned but not yet implemented.
- Covariate-aware adapters are planned but not yet implemented.
- The fake holdout benchmark is an adapter sanity check, not a model-quality leaderboard.
- This project is an adapter benchmark harness, not a production forecasting system.

## Where to Start

| Goal | Read this |
|---|---|
| Understand the architecture | [docs/architecture.md](docs/architecture.md) |
| Add a new backend | [docs/adding_backend.md](docs/adding_backend.md) |
| Understand adapter input modes | [docs/backend_contract.md](docs/backend_contract.md) |
| Understand model capabilities | [docs/model_capability_matrix.md](docs/model_capability_matrix.md) |
| Reproduce backend environments | [docs/envs.md](docs/envs.md) |
| See frozen benchmark summary | [results/summary_fake_holdout.md](results/summary_fake_holdout.md) |

## Model download

The first Chronos-2 run may download pretrained weights through AutoGluon / Hugging Face.
Make sure your environment has internet access or a preconfigured model cache.

## Install

```bash
conda create -n tsfm-zero python=3.11 -y
conda activate tsfm-zero

pip install -e .
pip install -e ".[chronos2]"
```

For local development:

```bash
pip install -e ".[dev,viz]"
```

## Backend Environments

Chronos-2, TimesFM 2.5, and Moirai2 are validated in backend-specific environments.

- Chronos-2 via AutoGluon 1.5.0 requires `transformers<4.58`.
- TimesFM 2.5 requires `transformers>=5.6.2` for `TimesFm2_5ModelForPrediction`.
- Moirai2 uses `uni2ts==2.0.0` with GluonTS.

Do not assume all backend extras can coexist in one environment:

```bash
# Avoid this for now:
pip install -e ".[chronos2,timesfm,moirai2]"
```

Use separate environments instead:

```bash
# Chronos-2 environment
pip install -e ".[chronos2]"

# TimesFM 2.5 environment
pip install -e ".[timesfm]"

# Moirai2 environment
pip install -e ".[moirai2]"
```

See [docs/envs.md](docs/envs.md) for the validated backend environment matrix and
reproduction commands.

## Quickstart

```python
from tsfm_lab import make_fake_X, forecast_zero_shot

X = make_fake_X(T=512, F=6)

result = forecast_zero_shot(
    X=X,
    pred_len=48,
    quantiles=[0.1, 0.5, 0.9],
    model_name="chronos2",
)

print(result.mean.shape)       # (48, 6)
print(result.quantiles.shape)  # (3, 48, 6)
```

## Reproduce the v0.1 Chronos-2 fake holdout baseline

Run:

```bash
python scripts/run_fake_holdout.py --model chronos2 --T 600 --F 6 --H 48 --seed 42
```

This creates generated reports under:

```text
results/runs/
```

The frozen v0.1 baseline record is stored in:

```text
results/chronos2_fake_holdout.md
```

Current reference metrics:

```text
mae: 0.424320
rmse: 0.533790
mean_pinball_loss: 0.133247
coverage_80: 0.722222
width_80: 1.213862
```

## Reference Fake Holdout Benchmark

v0.3.1 adds the reference result registry and generated summary layer.

The frozen reference benchmark is stored in:

```text
results/fake_holdout_reference.json
```

Generate the Markdown summary:

```bash
python scripts/collect_results.py
```

The generated summary is stored in:

```text
results/summary_fake_holdout.md
```

Current reference backends:

- `chronos2`
- `timesfm`
- `moirai2`

This benchmark is an adapter sanity benchmark, not a general model-quality
leaderboard.

## Adapter Modes vs Model-Family Capabilities

All adapters receive:

```text
X: [T, F]
```

However, the current adapter implementation may use only part of the model
family's possible capabilities.

| Backend | Adapter input mode | Family native multivariate | Family covariates |
|---|---|---|---|
| `chronos2` | `feature_as_item_univariate` | `yes_direct_pipeline` | `yes_direct_pipeline` |
| `timesfm` | `feature_as_item_univariate` | `not_current_hf_route` | `xreg_repo_route_not_current_hf_adapter` |
| `moirai2` | `feature_as_item_univariate` | `no` | `no` |

Planned:

| Backend | Adapter input mode | Purpose |
|---|---|---|
| `toto2` | `native_multivariate` | first native multivariate tensor backend |
| `chronos2_direct_covariate` | `target_with_covariates` | first covariate-informed backend |

See [docs/model_capability_matrix.md](docs/model_capability_matrix.md) for the
capability registry.

## Validation Utilities

Check backend environment health:

```bash
python scripts/check_backend_env.py --backend chronos2
python scripts/check_backend_env.py --backend timesfm
python scripts/check_backend_env.py --backend moirai2
```

Validate the reference result registry:

```bash
python scripts/validate_reference_results.py
```

Regenerate the fake holdout summary:

```bash
python scripts/collect_results.py
```

See [docs/release_checklist.md](docs/release_checklist.md) before creating a release tag.

## TimesFM 2.5 Backend Warning

TimesFM 2.5 support requires a Transformers build that provides:

```python
from transformers import TimesFm2_5ModelForPrediction
```

Install optional dependencies:

```bash
pip install -e ".[timesfm]"
```

This installs `transformers>=5.6.2`, which has been validated to expose
`TimesFm2_5ModelForPrediction`.

Run TimesFM in a separate environment from Chronos-2. AutoGluon Chronos-2 currently
requires `transformers<4.58`, while TimesFM 2.5 requires the newer TimesFM 2.5
Transformers API.

Do not use `TimesFmModelForPrediction` as a fallback. It can instantiate a
`timesfm2_5` checkpoint with the older `timesfm` model class and randomly initialize
many weights.

Run:

```bash
python examples/02_quickstart_timesfm.py
```

Or benchmark:

```bash
python scripts/run_fake_holdout.py --model timesfm --T 600 --F 6 --H 48 --seed 42
```

Current TimesFM reference metrics:

```text
mae: 0.440561
rmse: 0.557569
mean_pinball_loss: 0.138593
coverage_80: 0.756944
width_80: 1.345539
```

## Moirai2 Backend

Install optional dependencies in a dedicated environment:

```bash
pip install -e ".[moirai2]"
```

Run:

```bash
python examples/03_quickstart_moirai2.py
```

Or benchmark:

```bash
python scripts/run_fake_holdout.py --model moirai2 --T 600 --F 6 --H 48 --seed 42
```

Current Moirai2 reference metrics:

```text
mae: 0.475525
rmse: 0.592789
mean_pinball_loss: 0.155168
coverage_80: 0.833333
width_80: 1.804883
```

## Design contract

Every adapter must return `ForecastResult`.

```text
ForecastResult.mean:      [H, F]
ForecastResult.quantiles: [Q, H, F]
```

No adapter should expose backend-specific objects such as AutoGluon `TimeSeriesDataFrame`,
GluonTS forecast objects, or raw torch tensors to the public API.
