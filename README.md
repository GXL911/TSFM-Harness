# TSFM-Harness

TSFM-Harness is a **protocol-aware forecasting research harness** for comparing heterogeneous time-series systems under one explicit forecasting contract.

The project has two intentionally different usage levels:

```text
Research path (default)
Dataset → Task / Protocol → ForecastRequest → Model → ForecastResult → Metrics

Reproducible benchmark path (advanced)
Dataset → Task / Protocol → ForecastRequest → ForecastJob → Provider
→ Durable Run → ForecastResult → EvaluationEvidence
→ ExperimentEvidence → Acceptance / Comparison
```

The first path is where most model and electricity-market research should start. The second path exists for expensive runs, crash recovery, environment isolation, resumability, and publication-grade benchmark evidence. **Durable execution and governance are capabilities, not prerequisites for every experiment.**

## Start here: the research path

The protocol layer builds a model-legal `ForecastRequest`: future ground truth is absent, feature roles are explicit, and availability masks encode what the model may legally see.

For ordinary research you can execute that request directly:

```python
from tsfm_lab import forecast_request

result = forecast_request(
    request,
    model_name="last_value",  # or another registered adapter
)
```

This path is deliberately lightweight:

```text
ForecastRequest
      ↓
registered adapter
      ↓
ForecastResult
```

It does **not** require a `ForecastJob`, disk-backed run store, `RunEvent` stream, `EvaluationEvidence`, `AcceptancePolicy`, or `ComparisonSet`.

For the original target-only matrix interface, the compatibility API remains available:

```python
from tsfm_lab import forecast_values

point, quantiles = forecast_values(
    X,
    quantiles=[0.1, 0.5, 0.9],
    pred_len=24,
    model_name="last_value",
)
```

with:

```text
X[T,F] → point[H,F] + quantiles[Q,H,F]
```

Use this matrix API for smoke tests and simple target-only studies. Use `ForecastRequest` when leakage policy, covariates, masks, static features, or domain semantics matter.

## When the advanced path is worth using

Use the durable / benchmark path when at least one of these is true:

- a run is expensive enough that crash recovery matters;
- models live in different Python/Conda environments;
- a long rolling-origin experiment must resume safely;
- incomplete cells must never disappear silently from a result table;
- results are intended for a formal benchmark, paper table, or externally reviewed evidence package.

Then the canonical chain is:

```text
ForecastRequest
  → ForecastJob
  → ExecutionProvider
  → RunEvent / JobCommitted
  → canonical ForecastResult artifact
  → EvaluationEvidence
  → ExperimentPlan / ExperimentEvidence
  → AcceptanceReport / ComparisonSet
```

The advanced path does not define a different forecasting problem. It adds recovery, provenance, completeness, and comparability around the same request/result semantics.

## The small semantic core

A maintainer should first understand these concepts:

```text
Dataset
  ↓
Task + Availability
  ↓
Protocol / Origin
  ↓
ForecastRequest
  ↓
ForecastResult
  ↓
Metrics
```

These are the research-critical semantics.

The model is a **system under test**. It does not own task semantics, origin selection, leakage policy, or evaluation definitions.

Important invariants include:

- `ForecastWindow != ForecastRequest`: evaluation truth may exist in the control plane but future targets are structurally absent from the model-visible request.
- `ForecastRequest` is the exact model-legal payload; adapters may not silently discard newer semantics such as covariates or availability masks.
- electricity day-ahead decisions distinguish target delivery time from information availability / snapshot vintage.
- dataset revisions bind normalized semantic inputs, not just a human-written version label.

## Advanced infrastructure is optional

The following layers are intentionally secondary to the research mental model:

```text
ForecastJob / RunEvent / FileRunStore
ExecutionProvider / persistent subprocess worker
EvaluationEvidence
ExperimentPlan / ExperimentEvidence
AcceptancePolicy / ComparisonSet
External benchmark bridges
```

They solve real problems, but they should only enter a researcher's workflow when those problems are present.

In particular:

- `RunEvent` is **not ordinary logging**. It is durable execution truth used for recovery and commit state.
- stdout/stderr files used by subprocess providers are temporary diagnostic logs, not benchmark truth.
- benchmark governance is for completeness / acceptance / formal comparison; normal exploratory research can use direct metrics.

## Source map

### Research core

```text
src/tsfm_lab/
├── tasks/          # dataset/task/availability semantics
├── data/           # canonical ForecastDataset
├── protocol/       # origins, windows, model-visible requests
├── core/           # ForecastResult, semantics, artifact codec
├── adapters/       # backend-specific model projections
├── evaluation/     # metrics + canonical evaluation workflow
└── domains/
    └── electricity/ # day-ahead data/decision/compiler semantics
```

### Advanced reproducibility infrastructure

```text
src/tsfm_lab/
├── runtime/        # ForecastJob, RunEvent, RunState, FileRunStore
├── execution/      # provider-neutral physical execution and isolation
└── benchmark/      # experiment intent, completeness, acceptance, comparison
```

### Optional integrations / diagnostics

```text
src/tsfm_lab/
├── bridges/        # external benchmark translators; noncanonical
├── diagnostics/    # synthetic workflows; noncanonical
├── verification/   # backend/checkpoint checks; noncanonical
└── _internal/      # shared technical mechanisms, not domain truth
```

## Electricity direction

V1.0 Gate 0 is closed. The electricity domain already validates the hard semantic boundaries needed before real data work:

```text
normalized data identity
+ 15-minute market grid / DST handling
+ decision cutoff
+ historical snapshot vintage
+ request-aware adapters
+ persistent execution when needed
+ point-only forecasts
+ end-to-end accepted golden path
```

The next stage is **V1.0-A — Data / Market Calendar**: real European day-ahead data, bidding zones, market calendars, source manifests, historical fundamentals, and historical forecast vintages.

The project should not add more generic infrastructure unless a real workload demonstrates a correctness or scalability problem.

## Complexity budget

From V1.0 onward, new infrastructure should satisfy this rule:

```text
No concrete workload pain
        ↓
No new infrastructure
```

Concretely:

- no new abstraction without a second real implementation or semantic invariant;
- no storage-backend rewrite without measured filesystem / throughput pain;
- no new event without a demonstrated recovery or correctness requirement;
- no new governance rule without a real benchmark acceptance need;
- no new model capability taxonomy before real adapters require it.

The goal is not to make the repository look like a production platform. The goal is to keep **research correctness high while operational machinery stays optional and hidden until needed**.

## Current architecture status

```text
V0.8   Task / Semantic Contract       FROZEN
V0.9   Protocol / Visibility Runtime  FROZEN
V0.10  Durable Execution              FROZEN
V0.11  Evaluation OS                  FROZEN
V0.12  Benchmark Control Plane        FROZEN
V0.13  Backend Runtime                FROZEN
Compression Sprint                    FROZEN
V0.14  External Benchmark Bridges     FROZEN
V1.0   Electricity Domain Harness     NEXT
       Gate 0 readiness               CLOSED / GREEN
       V1.0-A Data / Market Calendar  NEXT
```

## Reading paths

- Researcher first read: this README, then `docs/forecast_semantics.md` and the relevant domain/adapter code.
- 10-minute architecture review: `REVIEWER_GUIDE.md`.
- Durable runtime / advanced benchmark path: `docs/runtime_architecture.md` and `docs/developer_guide.md`.
- V1.0 readiness closure: `docs/v1.0_electricity_readiness_closure.md`.
- Full documentation index: `docs/index.md`.
- Historical version contracts remain under `docs/v0.*` and the compression documents; they are design history, not required onboarding material.
