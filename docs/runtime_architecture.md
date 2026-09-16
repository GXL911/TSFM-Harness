# TSFM Runtime Harness Architecture

This document defines the architecture direction from the current adapter/evaluation harness toward a protocol-aware, resumable forecasting runtime.

## 1. Canonical Chain

```text
Data
  -> TaskSpec
  -> Protocol
  -> ForecastOrigin
  -> ForecastJob
  -> Model Projection
  -> Backend Execution
  -> ForecastResult
  -> Commit
  -> Evaluation
  -> Evidence
```

The model is a system under test, not the owner of experiment semantics. The harness owns the forecasting protocol, model-independent contracts, execution records, and evidence.

## 2. Forecast-Native Primitives

### `ForecastTaskSpec`

Defines what is being predicted, the horizon/context/quantile contract, the dataset schema, and the legal information set. It must not choose a model, retry policy, scheduler, or execution environment.

### `ForecastOrigin`

Defines one forecasting cut. `target_start_index` is the first row that may not enter target history and is the first row to evaluate. Context and target use half-open intervals:

```text
context: [context_start, target_start_index)
target:  [target_start_index, target_start_index + horizon)
```

This convention is frozen to prevent protocol-dependent off-by-one semantics.

### `ForecastJob` (V0.10 target)

Will bind one immutable task fingerprint, one origin, one model route, and one runtime policy. Jobs are the unit of scheduling, retry, evidence, replay, and failure accounting.

## 3. State Separation

The runtime must distinguish four state classes:

1. **Durable state** — task specifications, run/job status, committed artifacts, evidence.
2. **Runtime state** — loaded model objects, workers, queues, in-flight jobs.
3. **Model-visible state** — context window, covariates, static features, backend-native tensors/tables.
4. **Presentation state** — reports, summaries, tables, plots, CLI/UI views.

No report or model-specific representation should become the canonical source of truth.

## 4. Information Availability

Dataset schema and information availability are deliberately separate.

A dataset answers **what fields exist**. An availability contract answers **what values may legally be used at a forecast origin**.

The generic contract distinguishes:

- `target`: historical target only; no future target leakage;
- `observed`: observed covariate, optionally with publication lag;
- `known_future`: covariate legally available beyond the origin, with optional finite look-ahead;
- `static`: time-invariant information.

The European electricity domain layer will later extend this with release timestamps, revisions, market publication schedules, auction cutoffs, timezone/DST rules, and source-specific availability.

## 5. Invariants

The following invariants should survive every later version:

1. **Protocol owns evaluation semantics.** Adapters may convert representation but may not silently change origin, horizon, information set, or target definition.
2. **Semantic normalization is explicit.** Equal array shapes do not imply equal forecasting semantics.
3. **Future target leakage is impossible by contract.** Known-future features must be declared separately from observed features and targets.
4. **Task identity is deterministic.** A canonical task fingerprint changes whenever a semantic task field changes.
5. **Execution completion is not the same as durable commit.** V0.10 will introduce explicit run/job commit state.
6. **Failure is evidence.** Failed jobs and backend incompatibilities are recorded rather than edited into successful artifacts.
7. **Synthetic diagnostics, real checkpoint execution, and real-data protocol evidence remain distinct evidence levels.**
8. **Backends are systems under test.** The harness remains meaningful for classical, learned, foundation, and future agentic forecasting methods.

## 6. Version Plan

### V0.8 — Task Contract

Deliver:

- `DatasetSpec`
- `InformationAvailabilityContract`
- `ForecastOrigin`
- `ForecastTaskSpec`
- deterministic task fingerprint
- contract/invariant tests

No change to the existing `forecast_values()` / `forecast_zero_shot()` path is required in this version.

### V0.9 — Protocol Runtime

Add a rolling-origin protocol that consumes `ForecastTaskSpec` and generates validated `ForecastOrigin` objects. `single_holdout` becomes one protocol implementation rather than the evaluation architecture itself.

Core requirements:

- expanding/sliding context policies;
- origin stride;
- minimum history;
- deterministic origin enumeration;
- target/context materialization;
- information-availability projection;
- explicit leakage checks.

### V0.10 — Run State

Introduce:

```text
ForecastRun
  -> ForecastJob
  -> RunEvent
```

A job binds `(task_fingerprint, origin, model_route, runtime_policy)`. The runtime records pending/running/completed/failed states, artifacts, failures, attempts, and timestamps. Resume must skip already committed jobs and never infer success from a partially written output.

### V0.11 — Evaluation OS

Separate metric families:

- point accuracy;
- probabilistic accuracy;
- calibration;
- robustness;
- efficiency;
- protocol compliance.

Aggregation must retain origin/model/task identity rather than immediately collapsing results into one score.

### V0.12 — Backend Runtime

Promote backend environment isolation from documentation into a runtime abstraction. A backend executor should own environment identity, model loading, execution, timeout/cancellation, resource measurement, and structured failure classification.

### V0.13 — Benchmark Bridges

Bridge external benchmark/task definitions such as FEV and GIFT-Eval into the canonical `ForecastTaskSpec`/protocol representation. External benchmark code must not bypass harness protocol validation.

### V1.0 — European Day-Ahead Domain Harness

Build a domain protocol on top of the general runtime. It must model information availability at the actual forecast decision time, including timezone/DST handling, auction timing, publication lags/revisions, future covariate legality, and market-aware evaluation.

## 7. Non-Goals

The runtime should not:

- turn ordinary forecasting models into fake agents;
- make adapter count a primary architecture goal;
- hide backend-specific semantics behind one misleading tensor shape;
- silently repair model outputs when the behavior should be measured as a diagnostic;
- duplicate entire benchmark ecosystems when a bridge can preserve their task definitions.

## 8. Architecture Gate

A new feature belongs in the runtime only if it strengthens at least one link in:

```text
Protocol correctness
  -> execution correctness
  -> durable recovery
  -> reproducible evidence
  -> evaluation validity
```

Features that do not strengthen this chain should remain outside the core runtime until a concrete need is demonstrated.
