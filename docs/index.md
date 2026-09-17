# TSFM-Harness Docs

Start with the **current architecture** documents. Version-specific design/freeze documents and the compression-sprint process contract are historical contracts and should be read after the current mental model is clear.

## Current entry points

| Need | File |
|---|---|
| Project overview + canonical vs compatibility paths | [`../README.md`](../README.md) |
| 10-minute reviewer path | [`../REVIEWER_GUIDE.md`](../REVIEWER_GUIDE.md) |
| Current architecture / version composition | [`runtime_architecture.md`](runtime_architecture.md) |
| Maintainer workflow and change rules | [`developer_guide.md`](developer_guide.md) |
| Machine-readable truth ownership | [`architecture_truth_registry.json`](architecture_truth_registry.json) |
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
| Synthetic diagnostics | `../src/tsfm_lab/diagnostics/` |
| Backend verification | `../src/tsfm_lab/verification/` |
| Shared technical mechanisms | `../src/tsfm_lab/_internal/` |

## Historical frozen contracts

The V0.8–V0.13 documents explain the boundary that was frozen at each stage. `architecture_compression_sprint.md` records how the compression sprint was planned and executed; `architecture_compression_freeze.md` records the final closure state.

Current status:

```text
V0.8  Task / Semantic Contract       FROZEN
V0.9  Protocol / Visibility Runtime  FROZEN
V0.10 Durable Execution              FROZEN
V0.11 Evaluation OS                  FROZEN
V0.12 Benchmark Control Plane        FROZEN
V0.13 Backend Runtime                FROZEN
Compression Sprint                   FROZEN
V0.14 External Benchmark Bridges     NEXT
V1.0  Electricity Domain Harness     LATER
```

When current docs and an old design/process document use different status or “NEXT” labels, the current architecture/status documents and the compression freeze record take precedence; the old file records what was believed or planned at that historical point.
