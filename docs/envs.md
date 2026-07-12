# Backend Environment Matrix

This project keeps the public forecasting contract stable across adapters, but
backend dependencies do not currently fit cleanly into one Python environment.

## Matrix

| Backend | Extra | Validated Env | Key Packages | Status |
|---|---|---|---|---|
| Classical baselines | base install | `core` | `numpy` only | validated |
| Chronos-2 | `.[chronos2]` | `zero` | `autogluon.timeseries==1.5.0`, `transformers==4.57.6` | validated |
| Chronos2 Direct | `.[chronos2_direct]` | `zero-chronos2-direct` | `chronos-forecasting==2.2.2`, `transformers==4.57.6`, `torch==2.12.0` | validated |
| TimesFM 2.5 | `.[timesfm]` | `zero-timesfm25` | `transformers==5.6.2`, `TimesFm2_5ModelForPrediction` | validated |
| Moirai2 | `.[moirai2]` | `zero-moirai2` | `uni2ts==2.0.0`, `gluonts==0.14.4`, `torch==2.4.1+cpu` | validated |
| Toto2-4m | `.[toto2]` | `zero-toto2` | `toto-2==0.2.0`, `torch==2.11.0+cpu` | validated |
| Combined | `.[chronos2,chronos2_direct,timesfm,moirai2,toto2]` | single env | backend-specific dependency ranges | not supported |

## Constraint files

Backend-specific dependency boundaries are recorded under:

```text
constraints/chronos2.txt
constraints/chronos2_direct.txt
constraints/timesfm25.txt
constraints/moirai2.txt
constraints/toto2.txt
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


## Classical Baseline Controls

Environment:

```bash
python -m pip install -e .
```

Validated baseline adapters:

```text
last_value
seasonal_naive
moving_average
```

These adapters use only the core harness dependencies and require no backend-specific
model environment. They are non-trained sanity controls for the shared
`ForecastResult` contract and fake-holdout metric pipeline.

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

## Toto2-4m Validation

Environment:

```bash
conda create -n zero-toto2 python=3.12 -y
conda activate zero-toto2
```

Toto2 must use a dedicated Python environment. Do not install Toto2 into the
Chronos-2, TimesFM, or Moirai2 environments. The Toto2 package is installed from
the DataDog/toto GitHub repository and pinned through `constraints/toto2.txt`.

Install:

```bash
python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/toto2.txt
python -m pip check
```

Checks:

```bash
python scripts/check_backend_env.py --backend toto2
python scripts/backend_diagnostics/check_toto2.py
python examples/04_quickstart_toto2.py
python scripts/run_fake_holdout.py --model toto2 --T 600 --F 6 --H 48 --seed 42
```

Expected forecast semantics and metadata:

```text
python = 3.12.13
model_id = Datadog/Toto-2.0-4m
input_contract = X[T,F] -> target[1,F,T]
input_layout = joint_matrix
cross_feature_semantics = learned_joint
uncertainty_source = native_quantiles
uses_future_covariates = False
point_kind = q0.5_median
toto2_source = git+https://github.com/DataDog/toto.git@c5dab989dfa06c97d515a290bb696911c7fddd2b#subdirectory=toto2
```

Reference metrics:

```text
mae: 0.470952
rmse: 0.586333
mean_pinball_loss: 0.148357
coverage_80: 0.788194
width_80: 1.485510
```

## Chronos2 Direct Environment

This environment is used by the validated `chronos2_direct` backend.

```bash
conda create -n zero-chronos2-direct python=3.11 -y
conda activate zero-chronos2-direct

python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/chronos2_direct.txt
python -m pip check
```

This backend uses:

```text
Chronos2Pipeline.predict_quantiles(inputs=[X.T.copy()])
```

It does not expose:

```text
predict_df
future_df
covariates
```

Run:

```bash
python scripts/check_backend_env.py --backend chronos2_direct
python scripts/backend_diagnostics/check_chronos2_direct.py
python examples/05_quickstart_chronos2_direct.py
python scripts/run_fake_holdout.py --model chronos2_direct --T 600 --F 6 --H 48 --seed 42
```

Expected forecast semantics and metadata:

```text
python = 3.11.15
model_id = amazon/chronos-2
input_contract = X[T,F] -> inputs=[X.T.copy()]
input_layout = joint_matrix
cross_feature_semantics = learned_joint
uncertainty_source = native_quantiles
uses_future_covariates = False
point_kind = q0.5_median
raw_quantiles_shape = [6, 48, 3]
raw_mean_shape = [6, 48]
uses_predict_df = False
uses_future_covariates = False
```

Reference metrics:

```text
mae: 0.424320
rmse: 0.533790
mean_pinball_loss: 0.133247
coverage_80: 0.722222
width_80: 1.213862
```

The optional Chronos2 direct diagnostic script writes a local report to:

```text
results/runs/chronos2_direct_diagnostic_report.json
```

That report is generated output and should not be committed. The covariate
DataFrame path was validated during adapter development but is not exposed by the
`chronos2_direct` adapter.

## Release Packaging

Create clean release archives from git tags:

```bash
git archive --format=zip --output benchmark_<tag>.zip <tag>
```

Do not zip the working directory directly. That can include `.git/`, cache
directories, generated `results/runs/` files, and local temporary directories.


## Runtime contract notes

- `chronos2` and `moirai2` require an explicit pandas-compatible `freq`; there
  is no implicit hourly default in the adapter constructors.
- Toto2 defaults to `context_alignment_policy="strict"`. Use `"trim_left"` only
  when discarding leading rows is an explicit experiment choice. The result
  metadata records original/effective context lengths and dropped rows.
- Toto2 currently supports only `dtype="float32"` in the public harness.
  `float16` and `bfloat16` remain disabled until a real checkpoint smoke test
  verifies model/input dtype behavior on the target device.
- The public context contract rejects NaN/Inf, so Toto2 missing-value mode is
  fixed to `False` rather than exposed as an unreachable option.
