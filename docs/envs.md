# Backend Environment Matrix

This project keeps the public forecasting contract stable across adapters, but
backend dependencies do not currently fit cleanly into one Python environment.

## Matrix

| Backend | Extra | Validated Env | Key Packages | Status |
|---|---|---|---|---|
| Chronos-2 | `.[chronos2]` | `zero` | `autogluon.timeseries==1.5.0`, `transformers==4.57.6` | validated |
| TimesFM 2.5 | `.[timesfm]` | `zero-timesfm25` | `transformers==5.6.2`, `TimesFm2_5ModelForPrediction` | validated |
| Moirai2 | `.[moirai2]` | `zero-moirai2` | `uni2ts==2.0.0`, `gluonts==0.14.4`, `torch==2.4.1+cpu` | validated |
| Combined | `.[chronos2,timesfm,moirai2]` | single env | backend-specific dependency ranges | not supported |

## Constraint files

Backend-specific dependency boundaries are recorded under:

```text
constraints/chronos2.txt
constraints/timesfm25.txt
constraints/moirai2.txt
```

These files are lightweight documentation/installation anchors. They do not mean
a single combined backend environment is supported.

## Why Separate Environments?

Chronos-2 via AutoGluon currently depends on:

```text
transformers < 4.58
```

TimesFM 2.5 requires a Transformers build that exposes:

```python
from transformers import TimesFm2_5ModelForPrediction
```

This was validated with:

```text
transformers == 5.6.2
```

Installing all backend extras into the same environment is not a v0 goal. Keep
backend validation isolated unless a combined environment has been explicitly
validated.

## Chronos-2 Validation

Environment:

```bash
conda activate zero
```

Checks:

```bash
python -m pip check
python examples/00_quickstart_chronos2.py
python scripts/run_fake_holdout.py --model chronos2 --T 600 --F 6 --H 48 --seed 42
```

Reference metrics:

```text
mae: 0.424320
rmse: 0.533790
mean_pinball_loss: 0.133247
coverage_80: 0.722222
width_80: 1.213862
```

## TimesFM 2.5 Validation

Environment:

```bash
conda activate zero-timesfm25
```

Checks:

```bash
python -m pip check
python scripts/backend_diagnostics/check_timesfm_transformers.py
python examples/02_quickstart_timesfm.py
python scripts/run_fake_holdout.py --model timesfm --T 600 --F 6 --H 48 --seed 42
```

Loading integrity:

```text
model class: TimesFm2_5ModelForPrediction
model_type: timesfm2_5
missing_keys: 0
unexpected_keys: 0
mismatched_keys: 0
```

Reference metrics:

```text
mae: 0.440561
rmse: 0.557569
mean_pinball_loss: 0.138593
coverage_80: 0.756944
width_80: 1.345539
```

## Moirai2 Validation

Environment:

```bash
conda activate zero-moirai2
```

Checks:

```bash
python -m pip check
python scripts/backend_diagnostics/check_moirai2_uni2ts.py
python examples/03_quickstart_moirai2.py
python scripts/run_fake_holdout.py --model moirai2 --T 600 --F 6 --H 48 --seed 42
```

Spike observations:

```text
uni2ts: 2.0.0
gluonts: 0.14.4
torch: 2.4.1+cpu
forecast type: QuantileForecast
num forecasts: F
mean shape: (H,)
q=0.1 shape: (H,)
q=0.5 shape: (H,)
q=0.9 shape: (H,)
```

Reference metrics:

```text
mae: 0.475525
rmse: 0.592789
mean_pinball_loss: 0.155168
coverage_80: 0.833333
width_80: 1.804883
```

## Release Packaging

Create clean release archives from git tags:

```bash
git archive --format=zip --output benchmark_<tag>.zip <tag>
```

Do not zip the working directory directly. That can include `.git/`, cache
directories, generated `results/runs/` files, and local temporary directories.
