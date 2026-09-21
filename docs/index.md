# TSFM-Harness Docs

Start with the **research path**, not the historical version contracts. Durable execution and benchmark governance are advanced capabilities that should be read only when the experiment actually needs them.

## Choose a path

| Need | Start here |
|---|---|
| Run ordinary forecasting research | [`../README.md`](../README.md) — Research Path |
| Understand model / output semantics | [`forecast_semantics.md`](forecast_semantics.md) |
| Work on the electricity domain | [`v1.0_a_source_acquisition.md`](v1.0_a_source_acquisition.md), then [`v1.0_a_de_lu_market_scope.md`](v1.0_a_de_lu_market_scope.md) |
| Need crash recovery / isolated execution / resumability | [`runtime_architecture.md`](runtime_architecture.md) |
| Need formal benchmark completeness / acceptance | [`developer_guide.md`](developer_guide.md) and `../src/tsfm_lab/benchmark/` |
| Review the architecture quickly | [`../REVIEWER_GUIDE.md`](../REVIEWER_GUIDE.md) |

## Mental model

### Default research path

```text
Dataset
→ Task / Availability
→ Protocol / ForecastRequest
→ Model Adapter
→ ForecastResult
→ Metrics
```

This path does not require a disk-backed run store, `RunEvent`, `ExperimentEvidence`, or `AcceptancePolicy`.

### Advanced reproducibility path

```text
ForecastRequest
→ ForecastJob
→ ExecutionProvider
→ Durable Run / Commit
→ EvaluationEvidence
→ ExperimentEvidence
→ Acceptance / Comparison
```

Use it when recovery, multi-environment execution, completeness guarantees, or publication-grade provenance are needed.

## Current references

| Need | File |
|---|---|
| Project overview + lean/advanced usage split | [`../README.md`](../README.md) |
| **V1.0-A2 DE-LU source acquisition contract** | [`v1.0_a_source_acquisition.md`](v1.0_a_source_acquisition.md) |
| V1.0-A0/A1 DE-LU scope / market calendar | [`v1.0_a_de_lu_market_scope.md`](v1.0_a_de_lu_market_scope.md) |
| Current architecture / version composition | [`runtime_architecture.md`](runtime_architecture.md) |
| Maintainer workflow and change rules | [`developer_guide.md`](developer_guide.md) |
| Machine-readable truth ownership | [`architecture_truth_registry.json`](architecture_truth_registry.json) |
| V1.0 electricity readiness closure / authoritative Gate 0 status | [`v1.0_electricity_readiness_closure.md`](v1.0_electricity_readiness_closure.md) |
| V1.0 readiness design history | [`v1.0_electricity_readiness_review.md`](v1.0_electricity_readiness_review.md) |

## Specialized references

| Need | File |
|---|---|
| Backend environments | [`envs.md`](envs.md) |
| Forecast semantics | [`forecast_semantics.md`](forecast_semantics.md) |
| Model-family capabilities | [`model_capability_matrix.md`](model_capability_matrix.md) |
| Real backend verification | [`REAL_BACKEND_VERIFICATION.md`](REAL_BACKEND_VERIFICATION.md) |
| Release checks | [`release_checklist.md`](release_checklist.md) |
| Synthetic diagnostic summary | [`../results/summary_fake_holdout.md`](../results/summary_fake_holdout.md) |

## Source anchors

### Research core

| Concern | Source |
|---|---|
| Task / dataset semantics | `../src/tsfm_lab/tasks/` |
| Canonical data | `../src/tsfm_lab/data/dataset.py` |
| Protocol / visibility | `../src/tsfm_lab/protocol/` |
| Forecast artifact / result | `../src/tsfm_lab/core/` |
| Model adapters | `../src/tsfm_lab/adapters/` |
| Metrics / evaluation | `../src/tsfm_lab/evaluation/` |
| Electricity compiler / validation | `../src/tsfm_lab/domains/electricity/` |
| DE-LU source ledger | `../data_manifests/electricity/de_lu/sources.json` |

### Advanced reproducibility infrastructure

| Concern | Source |
|---|---|
| Durable execution truth | `../src/tsfm_lab/runtime/` |
| Physical execution / isolation | `../src/tsfm_lab/execution/` |
| Experiment governance | `../src/tsfm_lab/benchmark/` |

### Optional integrations

| Concern | Source |
|---|---|
| External benchmark translation | `../src/tsfm_lab/bridges/` |
| Synthetic diagnostics | `../src/tsfm_lab/diagnostics/` |
| Backend verification | `../src/tsfm_lab/verification/` |
| Shared technical mechanisms | `../src/tsfm_lab/_internal/` |

## Historical frozen contracts

The V0.8–V0.14 documents explain the boundary frozen at each stage. They are preserved for provenance and design history; they are not required reading before normal research work.

Current status:

```text
V0.8  Task / Semantic Contract       FROZEN
V0.9  Protocol / Visibility Runtime  FROZEN
V0.10 Durable Execution              FROZEN
V0.11 Evaluation OS                  FROZEN
V0.12 Benchmark Control Plane        FROZEN
V0.13 Backend Runtime                FROZEN
Compression Sprint                   FROZEN
V0.14 External Benchmark Bridges     FROZEN
V1.0  Electricity Domain Harness     IN PROGRESS
      A0/A1 DE-LU market calendar    CLOSED / GREEN
      A2 source acquisition contract IN PROGRESS
```

From V1.0 onward, new generic infrastructure should require a demonstrated workload problem. Prefer domain work and experiments over further abstraction.
