# TSFM Runtime Harness Architecture

This document defines the frozen architecture direction from the original adapter/evaluation harness toward a protocol-aware, reproducible, durable forecasting runtime.

## 1. Canonical Chain

```text
Data
  -> TaskSpec
  -> Protocol
  -> ForecastOrigin
  -> ForecastWindow
  -> ForecastRequest
  -> ForecastJob
  -> Model Projection
  -> Backend Execution
  -> ForecastResult
  -> Commit
  -> Evaluation
  -> Evidence
```

The model is a system under test, not the owner of experiment semantics. The harness owns the forecasting protocol, model-independent contracts, execution records, durability, and evidence.

## 2. Forecast-Native Primitives

### `ForecastTaskSpec` — V0.8 frozen

Defines what is being predicted, the horizon/context/quantile contract, dataset schema/revision, and legal information set. It does not choose a model, retry policy, scheduler, or execution environment.

### `ForecastOrigin` — V0.8 frozen

Defines one forecasting cut. `target_start_index` is the first row that may not enter target history and is the first row to evaluate. Context and target use half-open intervals:

```text
context: [context_start, target_start_index)
target:  [target_start_index, target_start_index + horizon)
```

This convention is frozen to prevent protocol-dependent off-by-one semantics.

### `ForecastWindow` — V0.9 frozen

Materializes one protocol-valid information set at an origin. It belongs to the control/evaluation plane and may contain the evaluation target. Historical availability remains aligned to the canonical time axis through explicit masks rather than silent row truncation.

### `ForecastRequest` — V0.9 frozen

Is the self-describing execution-plane projection of a window. It contains only model-legal inputs and cannot contain future evaluation targets. Adapters consume this semantic request and may change representation, but not forecasting protocol semantics.

### `ForecastJob` — V0.10 frozen

Binds one model-visible request to one model route and runtime-policy identity. Its semantic `job_id` is deterministic and run-independent, derived from:

```text
task_fingerprint
request_fingerprint
series_key
origin
model_route_fingerprint
runtime_policy_fingerprint
```

Jobs are the unit of scheduling, retry, durable artifacts, replay, and failure accounting.

### `RunEvent` / `RunState` — V0.10 frozen

`RunEvent` is canonical execution truth. `RunState` is a replayable projection of the ordered event stream and is not an independent source of truth.

The central durability invariant is:

```text
ForecastCompleted != JobCommitted
```

Only `JobCommitted` makes a job non-resumable.

See `docs/v0.10_durable_execution.md` for the complete frozen V0.10 contract.

## 3. State Separation

The runtime distinguishes four state classes:

1. **Durable state** — task/request identities, run events, committed artifacts, evidence.
2. **Runtime state** — loaded model objects, workers, queues, and in-flight jobs.
3. **Model-visible state** — context window, availability masks, covariates, static features, and backend-native projections.
4. **Presentation state** — reports, summaries, tables, plots, CLI/UI views.

No report, state snapshot, or model-specific representation may become canonical truth.

## 4. Information Availability

Dataset schema and information availability are deliberately separate.

A dataset answers **what fields exist**. An availability contract answers **what values may legally be used at a forecast origin**.

The generic contract distinguishes:

- `target`: historical target only; no future target leakage;
- `observed`: observed covariate, optionally with publication lag;
- `known_future`: covariate legally available beyond the origin, with optional finite look-ahead;
- `static`: time-invariant information.

The European electricity domain layer will later extend this with release timestamps, revisions, market publication schedules, auction cutoffs, timezone/DST rules, and source-specific availability.

## 5. Frozen Cross-Version Invariants

The following invariants must survive every later version:

1. **Protocol owns evaluation semantics.** Adapters may convert representation but may not silently change origin, horizon, information set, or target definition.
2. **Semantic normalization is explicit.** Equal array shapes do not imply equal forecasting semantics.
3. **Future target leakage is impossible by contract.** Ground truth may exist in `ForecastWindow` but cannot enter `ForecastRequest`.
4. **Task identity is deterministic.** A canonical task fingerprint changes whenever semantic task/data-revision fields change.
5. **Model-visible identity is deterministic.** The request fingerprint identifies the exact canonical execution request.
6. **Execution completion is not durable commit.** `ForecastCompleted` remains resumable until artifacts and `JobCommitted` are durably recorded.
7. **Run events are canonical execution truth.** `RunState` is reconstructed from events.
8. **Durable identity is self-verifying.** Scheduled job id, route/policy fingerprints, request path, and persisted request semantics must agree.
9. **Failure is evidence.** Failed/interrupted jobs and backend incompatibilities are recorded rather than edited into successful artifacts.
10. **Committed artifacts are immutable facts.** Event-backed artifact bytes are integrity-checked and cannot be silently overwritten.
11. **Synthetic diagnostics, real checkpoint execution, and real-data protocol evidence remain distinct evidence levels.**
12. **Backends are systems under test.** The harness remains meaningful for classical, learned, foundation, and future agentic forecasting methods.

## 6. Version Plan and Status

### V0.8 — Task Contract — FROZEN

Delivered:

- `DatasetSpec`
- `InformationAvailabilityContract`
- `ForecastOrigin`
- `ForecastTaskSpec`
- deterministic task fingerprint including data revision
- contract/invariant tests

### V0.9 — Protocol Runtime — FROZEN

Delivered:

- `ForecastDataset`
- rolling-origin protocol
- expanding/sliding context policy support
- deterministic origin enumeration and stride
- `ForecastWindow` materialization
- publication-lag/availability masking
- timestamp-bound origins
- ground-truth-free, self-describing `ForecastRequest`
- separate control/evaluation and execution-plane iteration

`single_holdout` is now conceptually one protocol case rather than the architecture itself.

### V0.10 — Durable Execution — FROZEN

Delivered:

```text
ForecastRequest
  -> ForecastJob
  -> RunEvent
  -> RunState projection
  -> durable artifact commit
  -> JobCommitted
```

Key properties:

- deterministic request and semantic job identity;
- self-verifying `JobScheduled` events;
- ground-truth-free request persistence;
- single-writer atomic `FileRunStore`;
- strictly sequenced event replay;
- `PENDING -> RUNNING -> SUCCEEDED_UNCOMMITTED -> COMMITTED` lifecycle with explicit `FAILED`/retry path;
- crash recovery for interrupted nonterminal attempts;
- artifact immutability and SHA-256/size verification;
- resume skips only committed jobs;
- run completion requires every scheduled job to be committed;
- Python 3.10/3.11/3.12 CI plus reference/evidence/lint gates.

V0.10 explicitly does not own backend process isolation, GPU scheduling, timeout/cancellation, distributed writers, or metric aggregation.

### V0.11 — Evaluation OS — NEXT

Evaluation must consume committed forecast artifacts rather than ephemeral model outputs.

Separate metric families:

- point accuracy;
- probabilistic accuracy;
- calibration;
- robustness;
- efficiency;
- protocol compliance.

Aggregation must retain task/origin/model/request identity rather than immediately collapsing results into one score.

### V0.12 — Backend Runtime

Promote backend environment isolation from documentation into a runtime abstraction. A backend executor should own environment identity, model loading, execution, timeout/cancellation, resource measurement, and structured failure classification while emitting facts compatible with the V0.10 durable contracts.

### V0.13 — Benchmark Bridges

Bridge external benchmark/task definitions such as FEV and GIFT-Eval into the canonical task/protocol representation. External benchmark code must not bypass harness protocol or leakage validation.

### V1.0 — European Day-Ahead Domain Harness

Build a domain protocol on top of the general runtime. It must model information availability at the actual forecast decision time, including timezone/DST handling, auction timing, publication lags/revisions, future covariate legality, and market-aware evaluation.

## 7. Non-Goals

The runtime should not:

- turn ordinary forecasting models into fake agents;
- make adapter count a primary architecture goal;
- hide backend-specific semantics behind one misleading tensor shape;
- let adapters own cutoff/origin/leakage policy;
- infer durable success from file existence or an in-memory model return;
- silently repair model outputs when the behavior should be measured as a diagnostic;
- duplicate entire benchmark ecosystems when a bridge can preserve their task definitions.

## 8. Architecture Gate

A new feature belongs in the runtime only if it strengthens at least one link in:

```text
Protocol correctness
  -> model-visible correctness
  -> execution correctness
  -> durable recovery
  -> reproducible evidence
  -> evaluation validity
```

Features that do not strengthen this chain should remain outside the core runtime until a concrete need is demonstrated.
