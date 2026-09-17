# TSFM Runtime Harness Architecture

This is the current architecture entry point for TSFM-Harness. Historical V0.9–V0.13 design/freeze documents and the compression-sprint process contract remain preserved; this file describes how the frozen layers compose **now**.

## 1. Ten-concept mental model

A maintainer should first learn only these concepts:

```text
Dataset
Task
Protocol
Request
Job
Provider
Run
Forecast
Evaluation
Experiment
```

Canonical flow:

```text
Dataset
   ↓
Task + Protocol
   ↓
Request
   ↓
Job
   ↓
Provider
   ↓
Run / Commit
   ↓
Forecast
   ↓
Evaluation
   ↓
Experiment Evidence
```

The many internal dataclasses support this flow; they are not all first-level mental-model objects.

## 2. Layered truth model

### Semantic truth — V0.8

`ForecastTaskSpec` answers:

> What forecasting problem is being asked?

It binds dataset schema/revision, horizon, context, quantiles, and information-availability semantics. Model route and execution provider are not task identity.

`ForecastOrigin.target_start_index` is the first target row. Context/target intervals are half-open:

```text
context: [context_start, target_start_index)
target:  [target_start_index, target_start_index + horizon)
```

### Visibility truth — V0.9

`ForecastWindow` belongs to the control/evaluation plane and may contain ground truth.

`ForecastRequest` is the model-visible projection and structurally excludes evaluation targets.

```text
ForecastWindow != ForecastRequest
```

Publication lag is represented by explicit availability masks rather than silently deleting time rows.

### Execution truth — V0.10

`ForecastJob` identifies one semantic computation:

```text
task fingerprint
+ request fingerprint
+ series/origin
+ model route fingerprint
+ runtime policy fingerprint
→ job_id
```

`run_id`, provider identity, attempt number, PID, and other execution-instance facts do not belong to semantic job identity.

`RunEvent` is canonical execution truth; `RunState` is its replayed projection.

```text
ForecastCompleted != JobCommitted
ProviderSuccess    != JobCommitted
```

Only durable event-backed commit makes the job non-resumable.

### Evaluation truth — V0.11

Evaluation consumes committed forecast truth rather than ephemeral model returns:

```text
Committed forecast artifact
      +
EvaluationTarget
      +
EvaluationPlan
      ↓
MetricRecord
      ↓
EvaluationEvidence
```

Metric records retain identity/provenance and sufficient statistics. `NOT_APPLICABLE` is explicit evidence rather than a missing row.

### Benchmark truth — V0.12

Benchmark identity is model-independent. An experiment binds systems under test to that benchmark and materializes the complete expected matrix **before execution**.

```text
BenchmarkSpec
      ↓
ExperimentSpec
      ↓
ExperimentPlan
      ↓
expected cells/jobs
```

Observed successes do not define experiment completeness.

```text
Observed results != complete benchmark
```

`ExperimentEvidence` resolves the expected matrix; `AcceptanceReport` applies a separate versioned policy; `ComparisonSet` admits only accepted compatible evidence.

### Execution mechanism / provenance — V0.13

V0.13 answers:

> How is an already-defined ForecastJob physically executed?

```text
ForecastJob
      ↓
ExecutionProvider
      ↓
ExecutionResult     # transient effect
      ↓
ExecutionCoordinator
      ↓
V0.10 RunEvent / artifact / JobCommitted
```

The provider never defines experiment semantics and never owns durable success.

Current providers:

- `InProcessProvider`
- `PythonSubprocessProvider`

A subprocess provider can point at a specific Python executable from a venv/Conda environment. Environment-manager CLI logic is intentionally outside the core runtime.

## 3. Current dependency direction

The frozen compression sprint repaired the important reverse dependencies.

Conceptually:

```text
                     core
                   ↙      ↘
                tasks    adapters
                  ↓         │
                 data       │
                  ↓         │
               protocol     │
                  ↓         │
                runtime ◄───┘
                  │
           ┌──────┴──────┐
           ↓             ↓
       execution      evaluation
           ↑             ↑
           └──── benchmark orchestration
```

Hard rules guarded by tests include:

```text
execution -X→ benchmark
execution -X→ evaluation
```

Benchmark dispatch may build an exact `ForecastJob` from an `ExperimentPlan` and hand it to execution; execution itself does not understand benchmark plans.

## 4. Canonical forecast artifact

`ForecastResult` is the normalized in-memory forecast object.

The canonical byte representation is owned by:

```text
tsfm_lab.core.forecast_artifact
```

Execution and evaluation both depend on this lower-level codec. `tsfm_lab.evaluation.artifacts` remains only a compatibility re-export after the compression freeze.

## 5. Canonical vs noncanonical systems

Canonical concerns:

```text
tasks/       semantic problem
data/        canonical data
protocol/    model-visible legality
runtime/     durable execution truth
execution/   physical execution mechanism
evaluation/  evaluation truth
benchmark/   experiment / acceptance / comparison truth
```

Noncanonical support concerns:

```text
diagnostics/   synthetic regression/inspection workflows
verification/  backend package/checkpoint/environment facts
```

Legacy/simple interfaces such as raw `X[T,F]` forecasting, direct array metrics, and single-holdout helpers remain useful compatibility APIs but do not replace the canonical truth layers.

## 6. Cross-version invariants

Every future version must preserve:

1. Protocol owns origin, horizon, target, and legal information-set semantics.
2. Future target leakage is structurally impossible through `ForecastRequest`.
3. Task, request, job, metric, experiment, and evidence identities are deterministic.
4. Model-specific projection never silently changes protocol semantics.
5. Provider execution is an effect; durable truth remains V0.10 `RunEvent` truth.
6. `ForecastCompleted != JobCommitted`.
7. Committed event-backed artifacts are immutable and integrity checked.
8. Failure/interruption is evidence and remains recoverable/inspectable.
9. Evaluation consumes committed forecast artifacts.
10. Benchmark identity is independent of the SUT.
11. Experiment completeness is measured against a predeclared expected matrix.
12. Evidence and acceptance are distinct.
13. Comparability requires explicit compatible benchmark/acceptance provenance.
14. Diagnostics and backend verification never become benchmark/evaluation truth.
15. Legacy adapter projection must preserve canonical target feature identity when producing normalized `ForecastResult` artifacts.

## 7. Frozen version status

| Version | Boundary | Status |
|---|---|---|
| V0.8 | Task / semantic contract | FROZEN |
| V0.9 | Protocol / visibility runtime | FROZEN |
| V0.10 | Durable execution | FROZEN |
| V0.11 | Evaluation OS | FROZEN |
| V0.12 | Benchmark control plane | FROZEN |
| V0.13 | Backend / execution-provider runtime | FROZEN |
| Compression Sprint | maintainability refactor | FROZEN |
| V0.14 | external benchmark bridges | NEXT |
| V1.0 | electricity day-ahead domain harness | LATER |

The version contracts live in the corresponding `docs/v0.*` documents. The compression process contract remains in `docs/architecture_compression_sprint.md`; its final result is recorded separately in `docs/architecture_compression_freeze.md`.

## 8. Frozen compression result

The compression sprint followed two rules:

```text
one semantic truth      → one owner
one technical mechanism → one implementation
```

Closed work includes:

- canonical JSON/SHA mechanics centralized in `_internal/canonical.py` for migrated identity paths;
- immutable file durability mechanics centralized in `_internal/durable_io.py` for immutable evaluation/benchmark stores;
- forecast artifact ownership moved from evaluation to core without changing frozen artifact bytes;
- benchmark plan dispatch moved out of execution;
- synthetic fake-holdout logic moved to diagnostics;
- backend smoke schema moved to verification;
- benchmark/evaluation/execution package facades reduced to small first-read surfaces;
- current documentation realigned to the actual architecture;
- one executable Golden Path added across Task/Protocol → Commit → Evaluation → Acceptance;
- identity, dependency, public-surface, artifact-byte, truth-owner, leakage, and legacy-compatibility regressions guarded in tests.

The Golden Path also exposed one real cross-layer defect: legacy array projection lost canonical target feature names. The execution adapter seam now restores `ForecastRequest.target_columns` onto the normalized `ForecastResult` before durable commit, while Evaluation keeps its strict identity check.

## 9. Architecture gate

A new core abstraction must answer a distinct semantic question. Do not add an abstraction merely because two files look similar.

Before accepting a core change, ask:

```text
Does this strengthen correctness, leakage safety, recovery,
reproducibility, completeness, comparability, or provenance?
```

If not, keep it outside the canonical core until a concrete requirement appears.

## 10. Next architecture work

Compression C0–C8 is closed. The next architecture phase is:

```text
V0.14 — External Benchmark Bridges
```

V0.14 should begin from the frozen compression point recorded in `docs/architecture_compression_freeze.md`. New benchmark bridges must translate external task/protocol definitions into the existing canonical contracts rather than bypassing Task, Protocol, Request, durable execution, or Evaluation truth.
