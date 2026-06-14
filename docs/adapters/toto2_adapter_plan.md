# Toto2 Adapter Plan

## Status

Implemented in v0.4.0.

## Target

- Backend key: `toto2`
- Model family: Toto 2.0
- Model ID: `Datadog/Toto-2.0-4m`
- Adapter input mode: `native_multivariate`
- Package: `toto-2`
- Model class: `toto2.Toto2Model`

## Why Toto2?

Toto2 is the first backend in TSFM-Harness that should preserve the feature
dimension as a native multivariate tensor.

Existing implemented backends use:

```text
feature_as_item_univariate
```

Toto2 uses:

```text
X[T,F] -> target[1,F,T]
```

## Official API Shape

Toto2 input:

```text
target:      [B, V, T]
target_mask: [B, V, T]
series_ids:  [B, V]
```

Toto2 output:

```text
quantiles: [9, B, V, H]
```

Source quantiles:

```text
[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
```

## TSFM-Harness Mapping

Input:

```text
X: [T,F]
```

Adapter conversion:

```text
X.T -> [F,T]
unsqueeze batch -> target[1,F,T]
```

Output conversion:

```text
raw_quantiles[9,1,F,H]
-> ForecastResult.point[H,F] using q0.5, with ForecastResult.mean as the legacy alias
-> ForecastResult.quantiles[Q,H,F]
```

## Scope

v0.4 supports:

- zero-shot inference
- `Datadog/Toto-2.0-4m`
- fixed Toto2 source quantiles `[0.1,...,0.9]`
- native multivariate mode
- no missing values in fake holdout

v0.4 does not support:

- fine-tuning
- exogenous covariates
- Toto 1.0
- larger Toto2 checkpoints
- arbitrary quantile interpolation
- GluonTS integration path
- real-data benchmark
- rolling backtest

## Default Inference Choices

```text
decode_block_size = None
has_missing_values = False
```

Rationale:

- fake holdout horizon is short;
- context has no missing values;
- `decode_block_size=None` uses a single forward pass;
- `has_missing_values=False` enables a faster path when the mask has no gaps.

## Environment

Recommended backend environment:

```bash
conda create -n zero-toto2 python=3.12 -y
conda activate zero-toto2

python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install "toto-2 @ git+https://github.com/DataDog/toto.git#subdirectory=toto2"
python -m pip check
```

## Acceptance Criteria

```bash
python scripts/backend_diagnostics/check_toto2.py
python examples/04_quickstart_toto2.py
python scripts/run_fake_holdout.py --model toto2 --T 600 --F 6 --H 48 --seed 42

python scripts/collect_results.py
python scripts/validate_reference_results.py
pytest
ruff check .
```
