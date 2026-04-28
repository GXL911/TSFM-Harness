# Moirai2 Adapter Plan

## Status

Implemented in v0.3.0.

This document defines how the Moirai2 adapter should fit into the existing
`tsfm_lab` zero-shot forecasting contract.

## Target

Primary target:

```text
Salesforce/moirai-2.0-R-small
```

Primary backend:

```text
Uni2TS + GluonTS
```

Registry key:

```text
moirai2
```

## Scope

v0.3 targets Moirai 2.0 only.

This adapter will not support:

- Moirai 1.x;
- Moirai-MoE;
- native multivariate `target_dim > 1`;
- future covariates;
- fine-tuning;
- rolling backtests.

Moirai 2.0 is treated as a univariate forecasting backend. Each input feature
column is mapped to one independent univariate series.

## Existing Project Contract

Every adapter must implement:

```python
forecast(
    X: np.ndarray,          # [T, F]
    quantiles: list[float],
    pred_len: int,
) -> ForecastResult
```

Every adapter must return:

```text
ForecastResult.mean:      [H, F]
ForecastResult.quantiles: [Q, H, F]
```

## Input Contract

The public input remains:

```text
X: [T, F]
```

The adapter maps columns to separate GluonTS items:

```text
X[:, 0] -> feature_0
X[:, 1] -> feature_1
...
X[:, F-1] -> feature_{F-1}
```

This matches the current feature-as-item contract used by Chronos-2 and TimesFM.

## Adapter Path

The intended adapter flow is:

```text
X [T,F]
-> pandas wide DataFrame
-> GluonTS PandasDataset(dict(df))
-> Uni2TS Moirai2Forecast
-> model.create_predictor(...)
-> predictor.predict(ds)
-> GluonTS forecast objects
-> ForecastResult
```

The adapter receives history-only context. It must predict after the end of the
provided context.

## No Split Inside Adapter

The official Uni2TS examples use GluonTS `split(...)` and
`generate_instances(...)` for evaluation workflows where the full time series
contains both context and holdout target windows.

The `tsfm_lab` adapter contract is different:

```python
forecast_zero_shot(X_context, pred_len=H)
```

The adapter input already excludes the future holdout. Therefore the adapter
must not call `split(ds, offset=-pred_len)`, because that would remove an
additional horizon from the historical context.

`split(...)` may be used in standalone evaluation spikes, but not inside
`Moirai2Uni2TSForecaster.forecast()`.

## Moirai2 Model Configuration

The v0.3 adapter should use:

```python
Moirai2Forecast(
    module=Moirai2Module.from_pretrained("Salesforce/moirai-2.0-R-small"),
    prediction_length=pred_len,
    context_length=min(configured_context_length, T),
    target_dim=1,
    feat_dynamic_real_dim=0,
    past_feat_dynamic_real_dim=0,
)
```

The default configured context length candidate is:

```text
1680
```

The effective context length should be capped by the available input length.

## Output Extraction

Prefer forecast-object accessors:

```python
forecast.mean
forecast.quantile(q)
```

Fallback only if quantile accessors are unavailable:

```python
forecast.samples
np.quantile(samples, q, axis=0)
```

The converter must produce:

```text
mean:      [H, F]
quantiles: [Q, H, F]
```

If any forecast object returns fewer than `pred_len` steps, the adapter should
raise a clear error.

## Dependency Policy

Core package dependencies must not include Uni2TS, GluonTS, or torch.

The v0.3 candidate optional dependency is:

```toml
moirai2 = [
    "uni2ts==2.0.0",
]
```

The adapter must lazy-import Uni2TS and GluonTS.

Validate in a dedicated backend environment:

```text
zero-moirai2
```

Do not assume this environment is compatible with the existing Chronos-2 or
TimesFM 2.5 backend environments.

## API Spike Questions

The API spike must answer:

1. Can `uni2ts==2.0.0` import `Moirai2Forecast` and `Moirai2Module`?
2. Can `Salesforce/moirai-2.0-R-small` load through `Moirai2Module.from_pretrained(...)`?
3. Can `predictor.predict(PandasDataset(dict(df_context)))` predict directly after the
   end of the provided context?
4. Does the returned forecast count equal `F`?
5. What concrete GluonTS forecast object type is returned?
6. Does `forecast.mean` have shape `[H]` for each item?
7. Does `forecast.quantile(q)` work for `0.1`, `0.5`, and `0.9`?
8. If `forecast.samples` exists, what shape does it have?
9. Does `prediction_length=H` return exactly `H` forecast steps?
10. Does `context_length=min(1680, T)` run cleanly?

## Testing Strategy

Unit tests should not load the real Moirai2 model.

Tests should cover:

- forecast-object conversion via `mean` plus `quantile(q)`;
- fallback conversion via `samples`;
- short forecast length errors;
- unsupported or malformed forecast object errors;
- returned `ForecastResult` shapes.

Real model loading should happen only in the spike, quickstart, or benchmark
script.

## v0.3 Acceptance Criteria

The following must pass before tagging v0.3:

```bash
pytest
ruff check .
python examples/03_quickstart_moirai2.py
python scripts/run_fake_holdout.py --model moirai2 --T 600 --F 6 --H 48 --seed 42
```

After validation, freeze the result in:

```text
results/moirai2_fake_holdout.md
```
