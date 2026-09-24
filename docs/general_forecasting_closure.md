# General Forecasting Closure

Status: **G0/G1/G2/G3 CLOSED; G4 SOURCE-MATERIALIZED, VALIDATION PENDING**

This program proves that the repository's canonical forecasting semantics are not an electricity-specific abstraction with generic names. The electricity day-ahead work remains the first deep domain frontend, while the forecasting core must survive representative generic tasks, alternative protocol implementations, adapter capability admission, external benchmark translation, and plan-native benchmark execution.

The repository-wide rule is:

> Claim <= committed source <= reproducible evidence <= validated closure.

## Closed baseline: G0-G3

G0-G2 were validated in a clean local checkout of commit `2a562e57d37f42d169a15a754aaed811c9e8d298` after hosted GitHub Actions quota became unavailable.

G3 was then validated locally from its final source-materialized branch state with:

```text
ruff check .             -> All checks passed!
git diff --check         -> clean
G3 bridge regression     -> 38 passed
full repository pytest   -> 400 passed
reference validator      -> Synthetic diagnostic artifacts are valid.
electricity evidence     -> A5 valid; A6 valid
```

`validate_evidence.py` reports that no accepted real-backend verification manifests are committed. That is an independent backend-evidence limitation and does not upgrade or downgrade the semantic/architectural G0-G3 closure.

### G0 — Core-8 semantic representability

`tests/test_general_forecasting_core.py` probes representative point-only, probabilistic, multi-target, panel, past-covariate, future-known, static-feature, and rich mixed requests. These probes establish **core representability**, not universal adapter support.

### G1 — Protocol and request-plan seam

`ForecastOriginProtocol` is structural rather than tied to `RollingOriginProtocol`.

`ForecastRequestPlan` is the model-independent denominator seam:

```text
Protocol / Domain Compiler
        ->
ForecastRequestPlan
        ->
Benchmark x Systems Under Test x Repetitions
```

The plan can contain already-compiled canonical requests. Its container does not require all requests to share one task fingerprint or horizon.

### G2 — Adapter capability admission

G2 makes one distinction machine-checkable:

```text
ForecastRequest can represent X
!=
current adapter route can consume X
```

`AdapterCapabilities` is tri-state (`supported`, `unsupported`, `unverified`), with `unverified` failing closed. Semantic incompatibility is checked before heavyweight backend loading.

The source audit preserves:

```text
multiple target columns != learned joint multivariate semantics
panel orchestration       != joint/global multi-series model input
capability support        != real package/checkpoint availability
```

### G3 — External benchmark semantic closure

G3 treats FEV and GIFT-Eval as abstraction stress tests rather than forcing the core to imitate every external benchmark detail.

Every audited limitation is classified by first proven root cause:

| Code | Kind |
| --- | --- |
| R1 | core representability gap |
| R2 | protocol representability gap |
| R3 | metric / reduction semantic mismatch |
| R4 | bridge implementation / data / control-plane debt |
| R5 | external ambiguity / underdetermined semantics |

The machine-readable registry is `src/tsfm_lab/bridges/semantic_audit.py`; reviewer derivations live in `docs/external_benchmark_semantic_closure.md`.

Key findings include:

- FEV point-only rejection was stale bridge debt: **R4 RESOLVED**.
- FEV context/timestamp geometry: **R2 OPEN**.
- FEV multivariate RMSE, MASE edge handling, and WQL reduction: **R3 OPEN**.
- FEV window-level arithmetic-mean aggregation binding: **R4 OPEN**.
- GIFT point forecast-source semantics: **R3 OPEN**.
- GIFT standard-grid WQL is aligned on the ordinary positive-denominator path, with request-local zero-denominator behavior remaining **R3 OPEN**.
- GIFT multivariate/past-dynamic positional axes are representable; missing canonical materialization is **R4 OPEN**, not R5.

No R1 or R5 gap has been proven in the currently audited surfaces.

## G4 — Request-plan-native benchmark execution

G4 closes the control-plane gap between an already-canonical `ForecastRequestPlan` and benchmark execution.

Before G4, `BenchmarkCaseSpec` required one fixed `ForecastTaskSpec` plus one origin protocol, and `ExperimentPlan` required every cell in a case to share that task fingerprint. That prevented a domain compiler from admitting physical-day requests whose exact task identity changes by origin.

G4 adds two mutually exclusive request-source modes:

```text
Legacy mode
  task + protocol
  -> materialize_request_plan(dataset, task, protocol)

Plan-native mode
  ForecastRequestPlan
  -> consume the already-compiled canonical requests directly
```

Exactly one source is authoritative. A plan-native case must not also declare `task` or `protocol`.

### Denominator identity

A plan-native case binds:

```text
protocol payload + protocol fingerprint
+ exact request membership fingerprints
+ evaluation-plan identity
```

Request fingerprints are sorted before entering case identity, so semantic membership is order-independent. Duplicate semantic requests are rejected rather than silently acting as hidden weighting; repeated trials remain the responsibility of `ExperimentSpec.repetitions`.

Legacy case identity payloads remain unchanged, preserving historical benchmark fingerprints.

### Experiment materialization

`materialize_experiment_plan()` now requires datasets only for legacy cases. A fully plan-native benchmark may be materialized with an empty dataset mapping.

For plan-native cells, `ExperimentPlan` validates exact request membership rather than forcing one case-level task fingerprint. `ExperimentCell` continues to self-verify that each request's own task fingerprint, request fingerprint, series key, and origin match the cell.

### A7 pressure test

The electricity compiler already derives horizon from the exact Europe/Berlin physical delivery-day grid. G4 therefore does not invent electricity-specific DST logic; it verifies that existing compiled requests survive the generic benchmark control plane unchanged.

The integration probe constructs three hourly physical days:

```text
spring DST short day -> horizon 23
normal day           -> horizon 24
autumn DST long day  -> horizon 25
```

They enter one `ForecastRequestPlan`, one benchmark case, and one experiment plan without padding, truncation, or normalization to a fixed horizon. This is the generic seam A7 needs before scaling to H60 `23/24/25` and M15 `92/96/100` delivery-day geometries.

## What remains intentionally open

### G4 validation

The G4 source tree must still run in a clean local checkout before being marked closed. Required gates are:

1. `tests/test_request_plan_benchmark.py` passes;
2. benchmark control-plane and plan-integrity regressions pass;
3. electricity compiler/DST regressions pass;
4. legacy benchmark identity remains unchanged;
5. `ruff check .` is clean;
6. `git diff --check` is clean;
7. full repository pytest passes;
8. existing evidence validators remain valid.

Until those gates pass, G4 remains **SOURCE-MATERIALIZED; VALIDATION PENDING**.

### A7 — Electricity experiment closure

G4 only opens the execution seam. It does not claim A7 closure. A7 still requires the complete denominator/no-silent-drops proof, aggregation semantics, DST slices, duration-weighted cross-regime reporting, failure ledger, evidence hashes, and reproducible runs.

## Non-goals

G0-G4 do not claim:

- universal time-series task support outside forecasting;
- every upstream model-family capability;
- real package/checkpoint verification for every adapter;
- semantic equivalence merely from equal metric names;
- full FEV or GIFT-Eval compatibility;
- that an external benchmark limitation must be repaired in the canonical core;
- A7 electricity experiment closure merely because plan-native execution is available.

The desired architecture is:

```text
domain/external definition
-> canonical request semantics
-> exact denominator identity
-> adapter capability admission
-> metric/reduction semantics
-> explicit fail-closed boundaries
-> reproducible evidence
```
