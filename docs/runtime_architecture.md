# TSFM Runtime Harness Architecture

This is the current architecture entry point for TSFM-Harness. Historical V0.9–V0.14 design/freeze documents and the compression-sprint process contract remain preserved; this file describes how the frozen layers compose **now**.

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

External benchmark bridges are optional translators **before** this canonical chain and do not add a new truth layer.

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

### External translation boundary — V0.14

V0.14 answers:

> Can an external benchmark definition be translated exactly into the existing canonical contracts?

```text
FEV / GIFT-Eval metadata
        ↓
tsfm_lab.bridges
        ↓
ForecastTaskSpec
RollingOriginProtocol
EvaluationPlan
BenchmarkCaseSpec
```

The bridge is **noncanonical**. It may record `BridgeProvenance`, but the resulting internal objects own their normal canonical fingerprints.

```text
representable exactly → translate
semantic gap          → fail closed
```

V0.14 freezes a conservative exact subset rather than approximating unsupported upstream semantics.

## 3. Current dependency direction

The compression sprint repaired the important reverse dependencies, and V0.14 preserves them.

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

external metadata
      ↓
   bridges
      ↓
tasks / protocol / evaluation / benchmark definitions
```

Hard rules guarded by tests include:

```text
execution -X→ benchmark
execution -X→ evaluation
bridges   -X→ execution
bridges   -X→ runtime
bridges   -X→ fev/gift_eval/gluonts/datasets runtime dependencies
```

Benchmark dispatch may build an exact `ForecastJob` from an `ExperimentPlan` and hand it to execution; execution itself does not understand benchmark plans.

## 4. Canonical forecast artifact

`ForecastResult` is the normalized in-memory forecast object.

The canonical byte representation is owned by:

```text
tsfm_lab.core.forecast_artifact
```

Execution and evaluation both depend on this lower-level codec. `tsfm_lab.evaluation.artifacts` remains only a compatibility re-export.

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

Noncanonical support/translation concerns:

```text
bridges/        external benchmark translation + provenance
diagnostics/    synthetic regression/inspection workflows
verification/   backend package/checkpoint/environment facts
```

Legacy/simple interfaces such as raw `X[T,F]` forecasting, direct array metrics, and single-holdout helpers remain useful compatibility APIs but do not replace the canonical truth layers.

## 6. V0.14 exact bridge boundary

### FEV

Frozen exact support:

```text
MAE                     exact
RMSE                    exact only for univariate targets
MASE                    rejected
WQL                     rejected
point-only tasks        rejected by current non-empty-quantile contract
timestamp cutoffs       rejected by current index protocol
nonrepresentable context ranges → rejected
```

The rejected metrics are not “TODO mappings”: their current reduction/undefined-value semantics are not proven identical to the internal metric contracts.

### GIFT-Eval

Frozen exact evaluation profile:

```text
MeanWeightedSumQuantileLoss
quantiles 0.1 .. 0.9
```

`MASE[0.5]` is intentionally not mapped because the external metric binds q=0.5 while the internal generic `mase` binds `ForecastResult.point`.

The bridge separately validates current submission metadata and the external 15-column result-row schema. Those validated rows remain external artifacts; they do not become internal evaluation/experiment evidence.

Multivariate GIFT-Eval configs require explicit stable target-column names.

## 7. Cross-version invariants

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
16. External benchmark provenance never replaces canonical internal identity.
17. Unsupported external semantics fail closed instead of being approximated.
18. Validated external result rows never become internal evidence by implication.

## 8. Frozen version status

| Version | Boundary | Status |
|---|---|---|
| V0.8 | Task / semantic contract | FROZEN |
| V0.9 | Protocol / visibility runtime | FROZEN |
| V0.10 | Durable execution | FROZEN |
| V0.11 | Evaluation OS | FROZEN |
| V0.12 | Benchmark control plane | FROZEN |
| V0.13 | Backend / execution-provider runtime | FROZEN |
| Compression Sprint | maintainability refactor | FROZEN |
| V0.14 | external benchmark bridges | FROZEN |
| V1.0 | electricity day-ahead domain harness | NEXT |

The version contracts live in the corresponding `docs/v0.*` documents. Compression history remains in its process/freeze records; V0.14 design history remains in `docs/v0.14_external_benchmark_bridges_design.md`, with final closure in `docs/v0.14_external_benchmark_bridges_freeze.md`.

## 9. Frozen compression result

The compression sprint followed two rules:

```text
one semantic truth      → one owner
one technical mechanism → one implementation
```

It centralized duplicated mechanisms, repaired dependency direction, demoted legacy workflows, compressed package facades, realigned docs, added the Golden Path, and froze regression gates around identity/ownership/dependency semantics.

The Golden Path also exposed one real cross-layer defect: legacy array projection lost canonical target feature names. The execution adapter seam now restores `ForecastRequest.target_columns` onto the normalized `ForecastResult` before durable commit, while Evaluation keeps its strict identity check.

## 10. Architecture gate

A new core abstraction must answer a distinct semantic question. Do not add an abstraction merely because two files look similar.

Before accepting a core change, ask:

```text
Does this strengthen correctness, leakage safety, recovery,
reproducibility, completeness, comparability, or provenance?
```

For external integration, also ask:

```text
Can the external semantics be represented exactly by the frozen canon?
```

If not, fail closed or perform an explicit semantic migration; do not hide the mismatch inside a bridge.

## 11. Next architecture work

V0.14 is closed. The next architecture phase is:

```text
V1.0 — Electricity Day-Ahead Domain Harness
```

V1.0 should build domain-specific data/protocol/decision evidence on top of the existing canonical chain rather than introducing a parallel runtime. External benchmark bridges remain optional translation boundaries.
