# TSFM-Harness Docs

Start with the **current architecture** documents. Version-specific design/freeze documents and process contracts are historical records and should be read after the current mental model is clear.

## Current entry points

| Need | File |
|---|---|
| Project overview + canonical vs compatibility paths | [`../README.md`](../README.md) |
| 10-minute reviewer path | [`../REVIEWER_GUIDE.md`](../REVIEWER_GUIDE.md) |
| Current architecture / version composition | [`runtime_architecture.md`](runtime_architecture.md) |
| **V1.0 electricity readiness closure / authoritative Gate 0 status** | [`v1.0_electricity_readiness_closure.md`](v1.0_electricity_readiness_closure.md) |
| V1.0 electricity readiness design / Gate 0 contract history | [`v1.0_electricity_readiness_review.md`](v1.0_electricity_readiness_review.md) |
| Maintainer workflow and change rules | [`developer_guide.md`](developer_guide.md) |
| Machine-readable truth ownership | [`architecture_truth_registry.json`](architecture_truth_registry.json) |
| V0.14 external bridge freeze | [`v0.14_external_benchmark_bridges_freeze.md`](v0.14_external_benchmark_bridges_freeze.md) |
| V0.14 external bridge design history | [`v0.14_external_benchmark_bridges_design.md`](v0.14_external_benchmark_bridges_design.md) |
| Compression freeze record | [`architecture_compression_freeze.md`](architecture_compression_freeze.md) |
| Compression process contract | [`architecture_compression_sprint.md`](architecture_compression_sprint.md) |

## Specialized references

| Need | File |
|---|---|
| Backend environments | [`envs.md`](envs.md) |
| Forecast semantics | [`forecast_semantics.md`](forecast_semantics.md) |
| Model-family capabilities | [`model_capability_matrix.md`](model_capability_matrix.md) |
| Real backend verification | [`REAL_BACKEND_VERIFICATION.md`](REAL_BACKEND_VERIFICATION.md) |
| Release checks | [`release_checklist.md`](release_checklist.md) |
| Synthetic diagnostic summary | [`../results/summary_fake_holdout.md`](../results/summary_fake_holdout.md) |
| Machine-readable synthetic diagnostic | [`../results/fake_holdout_reference.json`](../results/fake_holdout_reference.json) |

## Canonical source anchors

| Concern | Source |
|---|---|
| Task / dataset semantics | `../src/tsfm_lab/tasks/` |
| Canonical data | `../src/tsfm_lab/data/dataset.py` |
| Protocol / visibility | `../src/tsfm_lab/protocol/` |
| Forecast artifact codec | `../src/tsfm_lab/core/forecast_artifact.py` |
| Durable execution truth | `../src/tsfm_lab/runtime/` |
| Physical execution | `../src/tsfm_lab/execution/` |
| Evaluation truth | `../src/tsfm_lab/evaluation/` |
| Benchmark / experiment governance | `../src/tsfm_lab/benchmark/` |
| Electricity domain compiler / validation | `../src/tsfm_lab/domains/electricity/` — compiles to canon |
| External benchmark translation | `../src/tsfm_lab/bridges/` — noncanonical |
| Synthetic diagnostics | `../src/tsfm_lab/diagnostics/` — noncanonical |
| Backend verification | `../src/tsfm_lab/verification/` — noncanonical |
| Shared technical mechanisms | `../src/tsfm_lab/_internal/` |

## Historical frozen contracts

The V0.8–V0.14 documents explain the boundary frozen at each stage. Design/process documents preserve what was planned and believed at that time; freeze/closure documents record the final accepted contract.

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
V1.0  Electricity Domain Harness     NEXT — Gate 0 readiness CLOSED; V1.0-A next
```

When current docs and an old design/process document use different status or “NEXT” labels, the current architecture/status documents and the latest freeze/closure records take precedence; the old file remains historical evidence rather than being rewritten post hoc.
