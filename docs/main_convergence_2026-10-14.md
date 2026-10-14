# Main convergence and portability, 2026-10-14

This integration consolidates the existing research implementation with the
default branch, preserving its Git ancestry and historical evidence. It adds
portable study replay and installation fixes. It does not rerun a foundation
model or promote candidate research evidence to benchmark acceptance.

## Included research chain

| Source | Included head | Increment |
| --- | --- | --- |
| PR #1 | `45465e9` | Architecture and current-status convergence |
| General forecasting G0–G4 | `b6771ac` | Request plans, capability admission, bridges, plan-native benchmark |
| PR #2 | `df21c54` | Native Chronos2 requests and retained ETTh1 evidence |
| PR #3 | `4a9c14f` | Configurable study and retained ETTh1/ETTh2 evidence |
| PR #4 | `391e569` | Project and dataset review |
| PR #5 | `8f25a35` | Study responsibilities, shared IO, installed entry |
| PR #6 | `867ef75` | Unified mechanism probes and historical reader compatibility |

G0–G4 sits between PR #1 and PR #2's base. The integration includes that ancestry;
reviewing only the numbered PR diffs would omit this increment. A single rollup
PR targets main. The six earlier PRs retain their historical diffs and are
superseded by that integration, rather than rebased or force-pushed.

## Portability fixes

- Study manifests and tar member names use POSIX relative paths on every OS.
  Archive readers reject paths that can escape on Windows or POSIX.
- The persisted v1 hour/weekday cyclic calendar uses finite float64 lookup tables
  matching the original NumPy 2.3.5 Linux ETT study values. Windows/Linux libm or
  SIMD last-bit differences can no longer alter these request fingerprints.
  These values are timestamp-derived; no target data is used to derive features.
  The ordinary historical requests and all original archive identities remain
  unchanged, and replay still requires exact identity equality.
- `.gitattributes` fixes LF for source/configuration text and leaves historical
  evidence, data manifests, result artifacts and CSVs byte-preserved. Strict
  source verification continues to compare exact bytes. Old strict replay needs
  the recorded old source version; semantic replay runs against maintained code.
- Persistent-worker deadlines and elapsed time use the high-resolution monotonic
  performance counter, avoiding the coarse Windows GetTickCount64 clock.
- Floating metric aggregates and recorded cost totals use explicit `math.fsum`.
  Python 3.10/3.11 built-in float summation differs from Python 3.12; hosted CI
  exposed last-bit report changes. Stable summation preserves the original
  archive metrics, aggregates and reports without relaxing exact equality.
- The installed-wheel smoke selects `tsfm-study.exe` on Windows. A focused
  Windows PR/manual CI job covers historical replay, portability and a real
  wheel console run; main pushes retain the existing small Linux safety gate.

## Historical evidence protection

The integration does not rewrite `evidence/`, `data_manifests/`, or `results/`.
The 48-case primary/repeat archive, 144-cell successful study, 112-failed/32-success
first attempt and 1-accuracy/7-mechanism study remain the original bytes.
Independent semantic replay rebuilds tasks, requests, metrics and reports.
Archive integrity or completeness is not human acceptance of the backend.

## A7 candidate remains separate and OPEN

The existing `a7-clean-materialization@bb0c159` branch contains a protocol
generator, baseline runner and compact manifests. Its saved counts are 945
origins and 2,835 computed baseline cells. Inspection also found that
`scripts/run_de_lu_baseline_benchmark.py` imports
`tsfm_lab.diagnostics.electricity_benchmark`, which is absent from both that
branch and the current research line. The alternative staging branch's encoded
patch does not contain this diagnostic implementation either.

The original candidate protocol was independently regenerated from the current
A1 calendar and A5 freeze: all 945 origins, their schedule digest and the complete
compact protocol manifest match exactly. This checks the protocol definition;
it does not reproduce baseline prices, predictions or the missing full ledger.

The candidate is preserved at its original branch and commit. It is not merged
as a runnable baseline feature. Remaining requirements are:

1. Recover and review the missing diagnostic implementation and its tests.
2. Recover the exact raw source bytes and full cell ledger.
3. Bind the domain schedule to the current canonical request-plan boundary.
4. Reproduce the full ledger, identities, scoring and aggregate sufficient
   statistics, then complete CI and project acceptance.

A7 and broader G4 evidence acceptance, static/joint multi-series adapters,
trained baselines, a second native model, non-energy studies, and ENTSO-E
point-in-time data studies remain separate pending deliveries. This integration
does not label them completed.

## Validation record

The [committed validation record](validation/2026-10-14/checks.json) contains source
hashes and inspectable logs. Windows and Linux each passed 501 tests with one
optional FEV test skipped. The same actual wheel completed an outside-checkout
console run, strict current-source replay and archive verification on both OSes.
All 116 packaged Python files match the candidate source bytes; 38 protected
historical files match their original Git blobs. Synthetic/A5/A6 validators,
pinned Ruff 0.15.21 and diff whitespace checks passed. No model weights or heavy
ML environments were installed. Hosted Actions status is recorded separately
from these local checks; prior billing/spending restrictions prevented jobs
from starting and are not test execution evidence.
