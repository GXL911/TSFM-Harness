# Reviewer Guide

TSFM-Harness is a protocol-aware forecasting runtime for turning an explicit forecasting problem into leakage-safe model-visible requests, durable execution truth, evaluation evidence, and comparable experiment evidence.

Lightweight array APIs, diagnostics, verification, and external benchmark bridges are **support/translation paths**, not additional sources of canonical truth.

## Researcher review path

For the actual user workflow, start with:

1. `README.md`
2. `docs/current_status.md` — distinguish branch implementation, candidate evidence and acceptance.
3. `docs/research_study_entry.md`
4. `examples/studies/ett_information_v1.json`
5. `evidence/research_study_ett/README.md` and its report/replay package.
6. `src/tsfm_lab/study/` — orchestration of the existing semantic owners.

The [project review](docs/project_review_2026-10-05.md) records current architecture,
refactor priorities, actual dataset coverage and proposed research direction.
Its [dataset inventory](data_manifests/research/dataset_inventory_v1.json) separates
executed evidence, source inspection and future candidates.

## Maintainer review path

Read these in order:

1. `README.md`
2. `docs/runtime_architecture.md`
3. `src/tsfm_lab/tasks/spec.py`
4. `src/tsfm_lab/protocol/request.py`
5. `src/tsfm_lab/runtime/job.py`
6. `src/tsfm_lab/runtime/events.py`
7. `src/tsfm_lab/execution/coordinator.py`
8. `src/tsfm_lab/evaluation/contracts.py`
9. `src/tsfm_lab/benchmark/control.py`
10. `tests/test_golden_path.py`

For frozen architecture/bridge boundaries also inspect:

- `docs/architecture_compression_freeze.md`
- `docs/v0.14_external_benchmark_bridges_freeze.md`
- `docs/architecture_truth_registry.json`
- `tests/test_architecture_dependencies.py`
- `tests/test_identity_compatibility.py`
- `tests/test_public_surface.py`
- `tests/test_compression_closure.py`
- `tests/test_external_benchmark_bridges.py`

## Architecture in one chain

```text
ForecastDataset
→ ForecastTaskSpec + RollingOriginProtocol
→ ForecastRequest
→ ForecastJob
→ ExecutionProvider
→ RunEvent / JobCommitted
→ canonical ForecastResult artifact
→ EvaluationEvidence
→ ExperimentEvidence
→ AcceptanceReport / ComparisonSet
```

External benchmark bridges translate into this chain; they do not extend the chain with a second truth system.

## What to verify

### 1. Leakage boundary

`ForecastWindow` may contain evaluation ground truth because it belongs to the control/evaluation plane.

`ForecastRequest` must never contain that future target.

A backend may change representation but may not change the origin, target definition, horizon, or information-availability policy.

### 2. Identity boundary

`ForecastJob.job_id` identifies semantic computation, not a concrete process invocation.

Provider selection, PID, attempt number, and `run_id` must not silently alter semantic job identity. Model route/runtime policy changes may alter job identity when they are part of SUT semantics.

Legacy array projection is representation-only: normalized `ForecastResult.feature_names` must preserve canonical `ForecastRequest.target_columns` before durable commit.

### 3. Durable commit boundary

```text
ProviderSuccess != JobCommitted
ForecastCompleted != JobCommitted
```

Canonical execution truth is the ordered V0.10 `RunEvent` stream. `RunState` is a projection. Event-backed committed artifact bytes must be immutable and integrity checked.

### 4. Evaluation boundary

Canonical V0.11 evaluation consumes committed forecasts and explicit targets/plans.

Plain `dict[str, float]` output from the simple compatibility metrics API is not `EvaluationEvidence`.

Metric records preserve status, provenance, sufficient statistics, and metric-spec identity.

### 5. Benchmark completeness

A benchmark is model-independent. An experiment declares SUTs and materializes its expected matrix before execution.

Missing cells remain explicit; successful files discovered after the fact do not define what the experiment was supposed to contain.

### 6. Evidence vs acceptance

`ExperimentEvidence` records resolution of the intended matrix.

`AcceptanceReport` is a versioned policy decision applied to evidence. Acceptance must not mutate evidence.

Comparisons require compatible accepted experiment evidence.

### 7. Dependency direction

Execution must not import benchmark/evaluation control-plane modules.

Plan dispatch belongs to `benchmark.dispatch`; forecast artifact serialization belongs to `core.forecast_artifact`.

External bridge code must not import execution/runtime stores or external benchmark runtime packages. Bridges translate definitions only.

CI guards these constraints.

### 8. Public-surface size

Package facades intentionally expose only first-read concepts. Internal records/statuses/error subclasses remain in owning submodules or temporary compatibility attributes.

The bridge facade is also intentionally small. A new package-level export should have a clear architecture reason.

### 9. External benchmark bridge boundary

Review V0.14 with this rule:

```text
exactly representable → translate
not exactly representable → BridgeCompatibilityError
```

A reviewer should reject a bridge change that silently approximates:

- timestamp/index cutoff semantics;
- context-window semantics;
- feature identity;
- quantile requirements;
- metric forecast-type semantics;
- metric aggregation/reduction semantics.

Current exact subset:

```text
FEV MAE                  exact
FEV RMSE                 exact only univariate
FEV MASE / WQL           rejected
GIFT-Eval WQL            exact for 0.1..0.9 quantiles
GIFT-Eval MASE[0.5]      rejected
```

External source/version metadata belongs to `BridgeProvenance`. Provenance-only changes must not replace or mutate canonical `BenchmarkCaseSpec` identity.

GIFT-Eval result-row validation is an external schema check, not evidence import.

## Adapter review

Backend-native objects must normalize to:

```text
ForecastResult.point       [H,F]
ForecastResult.quantiles   [Q,H,F]
ForecastResult.point_kind
ForecastResult.semantics
ForecastResult.metadata
```

Heavy dependencies should remain lazy.

`ForecastSemantics` should distinguish input layout, cross-feature behavior, uncertainty source, and future-covariate use. A `joint_matrix` input alone does not imply learned cross-feature modeling.

## Diagnostics and backend verification

Synthetic fake-holdout artifacts are regression/inspection diagnostics. Their canonical owner is `tsfm_lab.diagnostics`, not Benchmark Truth.

Backend smoke/environment manifests establish package/checkpoint facts. Their canonical owner is `tsfm_lab.verification`, not Evaluation/Experiment Evidence.

Bridge provenance is noncanonical translation provenance, not benchmark truth.

Compatibility imports at older paths remain during the compatibility window. Their eventual removal requires an explicit deprecation decision.

## What this project is not

- Not a production forecasting service.
- Not a claim that synthetic metrics demonstrate model superiority.
- Not a single dependency environment for every TSFM backend.
- Not an adapter-count project.
- Not a system where the executor defines the experiment.
- Not a system where a result file existing on disk means the job committed.
- Not a wrapper that treats every upstream benchmark field as automatically equivalent to an internal contract.

## Current status

V0.8 through V0.14 and the Architecture Compression Sprint are frozen. V0.14 closure is recorded in `docs/v0.14_external_benchmark_bridges_freeze.md`; its design document remains historical rather than being rewritten post hoc.

The research branches add a real Chronos2 native-request candidate and a configurable
CSV study entry; consult `docs/current_status.md` for their evidence and acceptance
limits. Electricity A7 remains open and is a domain/protocol pressure test within
the general forecasting project. Further work should build on the existing
Task → Protocol → Request → execution → Evaluation → Experiment boundaries.
