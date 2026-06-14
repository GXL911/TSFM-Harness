# Chronos2 Direct / Covariate Adapter Plan

## Status

Runtime spike completed in v0.5 with a **GO** verdict.

Implemented in v0.6.0 as:

```text
chronos2_direct
```

Only Route A is implemented in v0.6. Route B remains deferred.

See:

```text
docs/adapters/chronos2_direct_spike_report.md
```

## Why This Spike Exists

The current `chronos2` backend uses the AutoGluon panel route:

```text
adapter_input_mode = feature_as_item_univariate
```

Chronos2 itself supports direct multivariate and covariate-informed forecasting,
but TSFM-Harness should verify the direct API before adding a new backend
variant.

## Source-Code Findings

Chronos2 exposes two candidate direct routes.

### Route A: Tensor/List Direct API

```text
X[T,F] -> inputs=[X.T]
```

Expected output:

```text
quantiles[0]: [F,H,Q]
mean[0]:      [F,H]
```

Candidate future backend:

```text
chronos2_direct
```

### Route B: Pandas `predict_df` API

```text
context_df + optional future_df + target=str|list[str]
```

Expected output columns:

```text
id
timestamp
target_name
predictions
quantile columns
```

Candidate future backend:

```text
chronos2_direct_covariate
```

This route was validated by the v0.5 diagnostic script, but it is not exposed by
the v0.6 `chronos2_direct` adapter.

## Questions To Answer

1. Does tensor/list direct multivariate inference work?
2. Does `predict_df(target=list[str])` work?
3. Does `future_df` work for known future covariates?
4. Does multi-target + `future_df` work?
5. Can output be converted to `ForecastResult(point[H,F], mean[H,F] legacy alias, quantiles[Q,H,F])`?
6. Which adapter variant should be implemented next?

## Micro-Experiments

### A. Tensor Multivariate

```python
quantiles, mean = pipeline.predict_quantiles(
    inputs=[X.T],
    prediction_length=H,
    quantile_levels=[0.1, 0.5, 0.9],
    batch_size=256,
)
```

Expected:

```text
quantiles[0].shape == [F,H,Q]
mean[0].shape      == [F,H]
```

### B. DataFrame Single Target

```python
pipeline.predict_df(..., target="y0")
```

Expected:

```text
H rows with predictions and quantile columns.
```

### C. DataFrame Multi Target

```python
pipeline.predict_df(..., target=["y0", "y1", "y2"])
```

Expected:

```text
F * H rows, grouped by target_name.
```

### D. DataFrame Future Covariates

```python
pipeline.predict_df(..., future_df=future_df, target="y0")
pipeline.predict_df(..., future_df=future_df, target=["y0", "y1", "y2"])
```

Expected:

```text
future_df accepted and outputs remain convertible to ForecastResult.
```

## GO / PARTIAL GO / NO-GO

### GO

If tensor multivariate, multi-target DataFrame, and future-covariate cases pass,
v0.6 can implement `chronos2_direct` and begin designing
`chronos2_direct_covariate`.

### PARTIAL GO

If tensor multivariate passes but covariate cases fail, v0.6 should only
consider `chronos2_direct`.

If single-target future covariates pass but multi-target future covariates fail,
a future `chronos2_direct_univariate_covariate` variant may be viable, but native
multivariate covariates are not ready.

### NO-GO

If tensor multivariate fails, `predict_df` output is ambiguous, `target_name` is
missing or unstable, or `future_df` validation behavior is unclear, do not add a
direct adapter yet.

## Non-Goals

- Do not register a covariate backend.
- Do not modify the current `chronos2` backend.
- Do not expose `predict_df`, `future_df`, or covariates through the v0.6 adapter.
