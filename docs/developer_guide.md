# Developer Guide

This guide is for maintainers changing TSFM-Harness after V0.13. It intentionally starts from the canonical runtime, not the historical raw-array quickstart.

For a first pass through the project, start with the runnable [study walkthrough](understand_project.md).
This guide describes the advanced infrastructure; route changes should also follow
[model extension](model_extension.md).

## 1. Learn the architecture in this order

```text
Dataset
→ Task + Protocol
→ Request
→ Job
→ Provider
→ Run / Commit
→ Forecast
→ Evaluation
→ Experiment
```

Source owners:

| Concern | Owner |
|---|---|
| Dataset/task semantics | `tasks/`, `data/` |
| Model-visible legality | `protocol/` |
| Job identity + durable truth | `runtime/` |
| Physical execution | `execution/` |
| Forecast normalization | `core/result.py`, `core/forecast_artifact.py` |
| Evaluation | `evaluation/` |
| Experiment/acceptance/comparison | `benchmark/` |
| Synthetic diagnostics | `diagnostics/` |
| Backend verification | `verification/` |
| Shared technical mechanics | `_internal/` |

Do not treat every dataclass as a first-level architecture concept. Internal objects such as `ExperimentCell`, `CellResolution`, `MetricRecord`, and provider metadata exist to enforce invariants inside the larger concepts above.

## 2. Truth ownership rules

Before changing code, identify the truth owner.

```text
ForecastTaskSpec     = forecasting problem
ForecastRequest      = exact model-visible information
ForecastJob.job_id   = semantic computation identity
RunEvent[]           = execution truth
ForecastResult bytes = forecast artifact truth
EvaluationEvidence   = evaluation closure
ExperimentPlan       = intended experiment matrix
ExperimentEvidence   = observed experiment closure
AcceptanceReport     = acceptance decision
ComparisonSet        = legal comparison membership
```

A report, dataframe, provider return, filesystem file without matching events, synthetic reference JSON, or backend smoke manifest must not silently replace one of these truths.

## 3. Dependency rules

The important boundary constraints are executable tests, not just diagrams.

Forbidden:

```text
execution → benchmark
execution → evaluation
runtime   → benchmark
runtime   → evaluation
protocol  → runtime/evaluation/benchmark
```

Allowed orchestration:

```text
benchmark.dispatch → execution
benchmark          → evaluation/runtime/protocol/data/tasks
evaluation         → runtime/protocol/core
execution          → runtime/protocol/core/adapters
```

If a proposed change requires a lower mechanism layer to import a higher control-plane layer, stop and move orchestration upward instead.

## 4. Forecast and adapter contract

Backends still normalize to `ForecastResult`:

```text
point:      [H,F]
quantiles:  [Q,H,F]
point_kind
semantics
metadata
```

`ForecastSemantics` records:

```text
input_layout
cross_feature_semantics
uncertainty_source
uses_future_covariates
```

Adapter metadata is provenance; semantic behavior belongs in `ForecastSemantics`.

The historical `X[T,F]` API remains a compatibility route. Canonical execution receives a `ForecastRequest`. The legacy projection is only legal when it can represent the request without dropping covariates, static features, or availability semantics. Otherwise it fails closed.

## 5. Adding or changing a backend

A backend change should normally remain local to `adapters/` plus verification/docs.

1. Define the route's `ForecastSemantics`.
2. Reuse `adapters/_common.py` validation/result helpers when possible.
3. Add converter/guard tests that do not download checkpoints.
4. Implement the adapter and register it in `core/registry.py`.
5. Keep heavy dependencies lazy.
6. Add/update the environment checker and backend quickstart when needed.
7. Run the synthetic diagnostic as a regression check.
8. Run a real backend smoke in an isolated environment for actual package/checkpoint claims.

Do **not** modify Task/Protocol/Runtime layers merely to accommodate one backend unless the existing semantic contract truly cannot express the requirement.

## 6. Adding or changing a protocol

Protocol changes belong above adapters.

A protocol owns:

```text
origin enumeration
context/window materialization
information availability
horizon/target semantics
```

Adapters may transform a legal `ForecastRequest` into model-native tensors/dataframes, but they may not choose a different cutoff, silently extend context, use future targets, or reinterpret covariate availability.

The leakage boundary is:

```text
ForecastWindow  # may contain evaluation_target
      ↓
ForecastRequest # cannot contain evaluation_target
```

## 7. Changing execution

`ExecutionProvider` answers only:

> How do I execute this already-defined ForecastJob?

`ExecutionCoordinator` translates provider effects into V0.10 durable truth.

Provider success is not durable success. The canonical sequence remains:

```text
JobStarted
→ provider effect
→ ForecastCompleted
→ forecast artifact
→ ArtifactCommitted
→ JobCommitted
```

If execution fails and `JobFailed` itself cannot be persisted, raise an execution-persistence error rather than silently leaving misleading state.

## 8. Changing evaluation

Canonical evaluation starts from a committed forecast artifact plus an explicit target/plan.

```text
EvaluationRequest
→ MetricRecord
→ AggregateRecord projections
→ EvaluationEvidence
```

A metric is not just a float. Preserve provenance, status, sufficient statistics, reduction semantics, and metric-spec identity.

`evaluation.metrics` and `evaluation.split` remain simple compatibility/diagnostic utilities; do not use them as canonical V0.11 evidence in new runtime work.

## 9. Changing benchmark/experiment logic

Benchmark identity is model-independent.

```text
BenchmarkSpec
→ ExperimentSpec
→ ExperimentPlan
```

`ExperimentPlan` must materialize the expected matrix before execution. Missing results remain explicit. `ExperimentEvidence` is observed truth; `AcceptanceReport` is a separate policy decision.

Plan-cell dispatch belongs in `benchmark.dispatch`, not `execution`.

## 10. Diagnostics and verification

Synthetic fake-holdout logic is canonical only for its own diagnostic artifact and lives under:

```text
tsfm_lab.diagnostics
```

Backend package/checkpoint/environment verification lives under:

```text
tsfm_lab.verification
```

Compatibility shims at older `benchmark.reference` and `evidence` import paths remain temporarily, but new code should use the canonical owners.

Neither diagnostics nor verification may be promoted into `EvaluationEvidence`/`ExperimentEvidence` without going through the canonical runtime contracts.

## 11. Shared mechanisms

`_internal/` may contain reusable **technical mechanisms**, never domain truth.

Current examples:

```text
_internal/canonical.py  # canonical JSON / SHA mechanics
_internal/durable_io.py # immutable filesystem durability mechanics
```

Do not introduce `BaseStore`, `UniversalIdentity`, or other generic frameworks merely to remove a few repeated lines. Share mechanisms; keep domain stores and semantic validation with their owners.

## 12. Public-surface policy

`benchmark`, `evaluation`, and `execution` package `__all__` lists are deliberately small first-read facades. Advanced implementation details remain available from owning submodules and some temporary compatibility attributes.

`tests/test_public_surface.py` guards against accidental namespace growth.

If you need to expose a new package-level symbol, justify why a maintainer should encounter it in the first 30 minutes of reading the project.

## 13. Local checks

Run:

```bash
pytest -q
python scripts/validate_reference_results.py
python scripts/validate_evidence.py
ruff check .
```

CI runs the core gate on Python 3.10, 3.11, and 3.12.

Important architecture regression tests include:

```text
test_task_contract.py
test_protocol_runtime.py
test_runtime_identity.py
test_durable_runtime.py
test_evaluation_os.py
test_benchmark_*.py
test_execution_runtime.py
test_execution_fail_closed.py
test_architecture_dependencies.py
test_identity_compatibility.py
test_public_surface.py
```

## 14. Change review checklist

Before merging a core change, answer:

1. Which canonical truth does this touch?
2. Does it change semantic identity bytes/fingerprints?
3. Does it introduce another owner for an existing truth?
4. Does it duplicate an existing technical mechanism?
5. Does it invert the dependency graph?
6. Can the change remain local to one semantic layer?
7. Is there a fail-closed regression test?
8. Does the first-read public surface stay small?

If the answer to 3, 4, or 5 is “yes,” the design needs another pass before more code is added.
