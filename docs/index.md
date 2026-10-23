# TSFM-Harness Docs

Use [`current_status.md`](current_status.md) for **current repository truth**. Historical V0.x design/freeze documents preserve the boundary that was true when each phase closed; they are not the source of current delivery status.

Current source integration and remaining gates: [main convergence, 2026-10-14](main_convergence_2026-10-14.md).

## Choose a path

| Document class | How to use it |
|---|---|
| Current user instructions | Start with [从一个实验理解整个项目](understand_project.md), then [study configuration](research_study_entry.md), [maintenance boundaries](study_maintenance.md), and [current status](current_status.md). |
| Historical design and evidence | V0.x design/freeze, dated reviews/convergence and closure reports explain their own phase. Their open recommendations do not override current status. |
| Compatibility interfaces | `forecast_values` / `forecast_zero_shot`, `study/runner.py` imports and `scripts/run_forecast_study.py` remain supported seams. The retired native ETT script verifies archives only; new studies use `tsfm-study`. |

| Need | Start here |
|---|---|
| Understand the whole project through one runnable experiment | [中文主线导读](understand_project.md) and `tsfm-study --demo --output .artifacts/demo` |
| Extend a route, record its environment, choose probe rules | [模型扩展与证据边界](model_extension.md) |
| Review the second native model and matched-window study | [TimesFM3 实施与验收](timesfm3_native_research.md), [真实证据](../evidence/timesfm3_native_v1/README.md) |
| Continue an interrupted study | [断点恢复与简化记录](study_resume.md) |
| Collect and study two real ENTSO-E zones | [两区原始数据与研究入口](entsoe_two_zone.md) |
| Review the A7 reconstruction, real non-energy study and next research gates | [本轮实施与验收](research_round_a7_seoul.md), [A7 evidence](../evidence/electricity_a7_reconstruction_v2/README.md), [Seoul evidence](../evidence/research_study_seoul/README.md) |
| Ordinary forecasting research | [`../README.md`](../README.md) — Researcher path |
| Configure a complete CSV study and independently replay its report | [`research_study_entry.md`](research_study_entry.md) |
| Crash recovery / isolated execution / resumability | [`runtime_architecture.md`](runtime_architecture.md) |
| Raw `X[T,F]` compatibility | [`../README.md`](../README.md) — Legacy compatibility path |
| Understand model/output semantics | [`forecast_semantics.md`](forecast_semantics.md) |
| Review the real Chronos2 native-request closure | [`chronos2_native_closure.md`](chronos2_native_closure.md) — results, negative ablation, and replay commands |
| Work on the electricity domain | [`v1.0_a_de_lu_market_scope.md`](v1.0_a_de_lu_market_scope.md), then the A2–A7 documents below |
| Review the architecture quickly | [`../REVIEWER_GUIDE.md`](../REVIEWER_GUIDE.md) |
| Review project direction, refactor priorities and actual dataset coverage | [`project_review_2026-10-05.md`](project_review_2026-10-05.md) and [dataset inventory](../data_manifests/research/dataset_inventory_v1.json) |

## Three mental models

### Researcher path — default

```text
Dataset
→ Task / Availability
→ Protocol / ForecastRequest
→ Model Adapter
→ ForecastResult
→ Metrics
```

Use this unless the experiment has a concrete recovery, isolation, completeness, or publication-grade provenance requirement.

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

This path adds operational and evidentiary guarantees around the same forecasting semantics.

### Legacy compatibility path

```text
X[T,F]
→ registered adapter
→ ForecastResult-compatible outputs
```

This path is intentionally narrow and noncanonical. It may not silently discard richer `ForecastRequest` semantics.

## Current electricity chain

```text
Official source bytes
→ Source / raw-capture contract
→ Physical market calendar
→ Information-set evidence contract
→ SMARD normalization
→ Dataset freeze
→ Real-data smoke
→ Rolling-origin benchmark protocol (A7, CLOSED / reconstruction v2)
```

Current references:

| Station | File | Status |
|---|---|---|
| Current truth | [`current_status.md`](current_status.md) | authoritative |
| A0/A1 scope + market calendar | [`v1.0_a_de_lu_market_scope.md`](v1.0_a_de_lu_market_scope.md) | closed |
| A2 source acquisition | [`v1.0_a_source_acquisition.md`](v1.0_a_source_acquisition.md) | closed |
| A2R raw capture | [`v1.0_a_raw_capture.md`](v1.0_a_raw_capture.md) | closed |
| A3 normalization | [`v1.0_a_smard_normalization.md`](v1.0_a_smard_normalization.md) | closed |
| A4 information-set contracts | [`v1.0_a_information_set_contracts.md`](v1.0_a_information_set_contracts.md) | core closed; exact vintage optional |
| A5 dataset freeze | [`v1.0_a_dataset_freeze.md`](v1.0_a_dataset_freeze.md) | closed |
| A6 real-data smoke | [`v1.0_a_real_data_smoke.md`](v1.0_a_real_data_smoke.md) | closed |
| A7 benchmark protocol | [`v1.0_a_benchmark_protocol.md`](v1.0_a_benchmark_protocol.md) | closed / reconstruction v2 |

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

### Advanced reproducibility infrastructure

| Concern | Source |
|---|---|
| Durable execution truth | `../src/tsfm_lab/runtime/` |
| Physical execution / isolation | `../src/tsfm_lab/execution/` |
| Experiment governance | `../src/tsfm_lab/benchmark/` |

### Optional integration / diagnostics

| Concern | Source |
|---|---|
| External benchmark translation | `../src/tsfm_lab/bridges/` |
| Synthetic diagnostics | `../src/tsfm_lab/diagnostics/` |
| Backend verification | `../src/tsfm_lab/verification/` |
| Shared technical mechanisms | `../src/tsfm_lab/_internal/` |

## Historical frozen contracts

```text
V0.8  Task / Semantic Contract       FROZEN
V0.9  Protocol / Visibility Runtime  FROZEN
V0.10 Durable Execution              FROZEN
V0.11 Evaluation OS                  FROZEN
V0.12 Benchmark Control Plane        FROZEN
V0.13 Backend Runtime                FROZEN
Compression Sprint                   FROZEN
V0.14 External Benchmark Bridges     FROZEN
```

From V1.0 onward, new generic infrastructure requires demonstrated workload pain. Prefer domain work and experiments over additional generic abstraction.
