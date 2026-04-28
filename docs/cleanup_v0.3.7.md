# v0.3.7 Cleanup Notes

This cleanup keeps the public API and backend behavior unchanged.

## What changed

- Added `src/tsfm_lab/core/contracts.py` as the single source of truth for:
  - adapter input modes
  - core metadata keys
  - reference-result schema constants
  - required metric names
- Added `src/tsfm_lab/adapters/_common.py` for:
  - common input preparation
  - common quantile/horizon validation
  - standardized `ForecastResult` construction
- Added `src/tsfm_lab/benchmark/reference.py` for:
  - reference JSON loading
  - summary generation
  - reference payload validation
  - stale-summary validation
- Reduced `scripts/collect_results.py` and `scripts/validate_reference_results.py` to thin CLI wrappers.
- Renamed backend discovery scripts from `scripts/spikes/` to `scripts/backend_diagnostics/`.
- Added release hygiene:
  - `.gitignore`
  - `LICENSE`
  - `.github/workflows/ci.yml`
  - `constraints/chronos2.txt`
  - `constraints/timesfm25.txt`
  - `constraints/moirai2.txt`
- Added tests for:
  - adapter common helpers
  - shared contract constants
  - quantile crossing diagnostic

## What did not change

- `forecast_zero_shot(...)` public API
- `ForecastResult(mean[H,F], quantiles[Q,H,F])` contract
- backend registry names
- backend-specific conversion behavior
- frozen reference metrics

## Validation run in cleanup container

```text
pytest: 73 passed
python scripts/validate_reference_results.py: passed
python -m py_compile: passed
```

`ruff` was not available in the execution container, but the GitHub Actions
workflow now runs `ruff check .` in CI after installing the `dev` extra.
