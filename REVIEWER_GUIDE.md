# Reviewer Guide

TSFM-Harness is a protocol-aware forecasting runtime for turning an explicit forecasting problem into leakage-safe model-visible requests, durable execution truth, evaluation evidence, and comparable experiment evidence.

The project still contains lightweight array APIs and synthetic diagnostics, but they are **compatibility/support paths**, not the architecture definition.

## 10-minute review path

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

For compression/freeze boundaries also inspect:

- `docs/architecture_compression_freeze.md`
- `docs/architecture_truth_registry.json`
- `tests/test_architecture_dependencies.py`
- `tests/test_identity_compatibility.py`
- `tests/test_public_surface.py`
- `tests/test_compression_closure.py`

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

The central review question is whether each transition preserves its semantic boundary.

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

Metric records should preserve status, provenance, sufficient statistics, and metric-spec identity.

### 5. Benchmark completeness

A benchmark is model-independent. An experiment declares SUTs and materializes its expected matrix before execution.

Missing cells must remain explicit; successful files discovered after the fact must not define what the experiment was supposed to contain.

### 6. Evidence vs acceptance

`ExperimentEvidence` records resolution of the intended matrix.

`AcceptanceReport` is a versioned policy decision applied to evidence. Acceptance must not mutate evidence.

Comparisons require compatible accepted experiment evidence.

### 7. Dependency direction

Execution must not import benchmark/evaluation control-plane modules.

Plan dispatch belongs to `benchmark.dispatch`; forecast artifact serialization belongs to `core.forecast_artifact`.

CI guards the key dependency constraints.

### 8. Public-surface size

The package facades intentionally expose only first-read concepts. Internal records/statuses/error subclasses remain in owning submodules or temporary compatibility attributes.

A new package-level export should have a clear first-read architecture reason.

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

Compatibility imports at older paths remain after the compression freeze during the compatibility window. They should not be used to infer truth ownership, and their eventual removal requires an explicit deprecation decision.

## What this project is not

- Not a production forecasting service.
- Not a claim that synthetic metrics demonstrate model superiority.
- Not a single dependency environment for every TSFM backend.
- Not an adapter-count project.
- Not a system where the executor defines the experiment.
- Not a system where a result file existing on disk means the job committed.

## Current status

V0.8 through V0.13 and the Architecture Compression Sprint are frozen. The compression result is recorded in `docs/architecture_compression_freeze.md`; `docs/architecture_compression_sprint.md` remains the historical process contract and is not rewritten to simulate a post-hoc plan.

The next architecture phase is **V0.14 External Benchmark Bridges**. New bridge work should start from the frozen compression point and preserve the existing Task → Protocol → Request → durable execution → Evaluation boundaries rather than bypassing them.
