# Chronos2 Direct API Spike Report

## Status

v0.5 runtime spike result: **GO**.

This report summarizes the local diagnostic run for Chronos2 direct API paths.
It does not define a supported TSFM-Harness backend yet.

## Environment

```text
environment = zero-chronos2-direct
chronos-forecasting = 2.2.2
transformers = 4.57.6
torch = 2.12.0
model_id = amazon/chronos-2
device = cpu
```

## Diagnostic Command

```bash
python scripts/backend_diagnostics/check_chronos2_direct.py
```

The local JSON report is written to:

```text
results/runs/chronos2_direct_spike_report.json
```

This JSON report is generated output and is not committed.

## Results

| Case | Status | Key observation |
|---|---|---|
| Tensor multivariate | passed | `inputs=[X.T]` returned `quantiles[0]: [3,24,3]` and `mean[0]: [3,24]` |
| DataFrame single target | passed | `target="y0"` returned 24 rows with predictions, quantiles, and `target_name` |
| DataFrame multi target | passed | `target=["y0","y1","y2"]` returned 72 rows with 24 rows per target |
| Single target + future covariate | passed | `future_df` accepted and returned expected single-target output |
| Multi target + future covariate | passed | `future_df` accepted and returned 24 rows per target |

## ForecastResult Convertibility

The tensor/list direct path is directly convertible to the TSFM-Harness contract:

```text
Chronos2 raw:
    quantiles[0]: [F,H,Q]
    mean[0]:      [F,H]

TSFM-Harness:
    mean:      [H,F]
    quantiles: [Q,H,F]
```

Candidate conversion:

```python
mean_arr = mean[0].T
q_arr = quantiles[0].transpose(2, 1, 0)
```

## Verdict

The v0.5 spike supports a **GO** decision for designing a future:

```text
chronos2_direct_multivariate
```

It also supports beginning a separate design for:

```text
chronos2_direct_covariate
```

because both single-target and multi-target `future_df` cases passed.

## Non-Claims

This spike does not:

- register a new backend;
- change the existing `chronos2` AutoGluon adapter;
- add reference benchmark metrics;
- compare model quality;
- define the final covariate adapter contract.
