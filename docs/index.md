# TSFM-Harness Documentation Index

> Use [`current_status.md`](current_status.md) for **current repository truth**. Historical design and freeze records are preserved at the bottom for provenance and do not override current status.

---

## 1. Start Here (4 Core Guides)

| Guide | Who It's For |
| :--- | :--- |
| [**从一个实验理解整个项目 (`understand_project.md`)**](understand_project.md) | Best first read (Chinese): walks through one runnable `tsfm-study --demo` end-to-end |
| [**Study Configuration & Replay (`research_study_entry.md`)**](research_study_entry.md) | How to write a study JSON config, run `--explain` / `--inspect` / `--verify`, and interpret reports |
| [**Forecast Semantics (`forecast_semantics.md`)**](forecast_semantics.md) | Exact definitions of origins, availability masks, feature roles, and point/quantile outputs |
| [**Current Delivery Status (`current_status.md`)**](current_status.md) | Authoritative summary of completed studies, boundaries, and active capabilities |

---

## 2. Completed Empirical Studies & Offline Replay Evidence

| Study | Implementation / Scope Guide | Offline-Replayable Evidence |
| :--- | :--- | :--- |
| **ETTh1 / ETTh2 (Chronos-2 + FEV Differential)** | [`chronos2_native_closure.md`](chronos2_native_closure.md) | [`evidence/research_study_ett/README.md`](../evidence/research_study_ett/README.md) |
| **Seoul Bike Demand (Chronos-2)** | [`research_round_a7_seoul.md`](research_round_a7_seoul.md) | [`evidence/research_study_seoul/README.md`](../evidence/research_study_seoul/README.md) |
| **TimesFM-3 Matched Study (ETTh1 + Seoul + API Diff)** | [`timesfm3_native_research.md`](timesfm3_native_research.md) | [`evidence/timesfm3_native_v1/README.md`](../evidence/timesfm3_native_v1/README.md) |
| **ENTSO-E Two-Zone SDAC (DE-LU & FR 15min/Hourly)** | [`entsoe_two_zone.md`](entsoe_two_zone.md) | [`evidence/research_study_entsoe/README.md`](../evidence/research_study_entsoe/README.md) |
| **DE-LU H60→M15 Reference Benchmark (2,835 cells)** | [`v1.0_a_benchmark_protocol.md`](v1.0_a_benchmark_protocol.md) | [`evidence/electricity_a7_reconstruction_v2/README.md`](../evidence/electricity_a7_reconstruction_v2/README.md) |

---

## 3. Architecture, Extension & Maintenance Guides

| Topic | Document |
| :--- | :--- |
| Fast architecture & invariant review | [`../REVIEWER_GUIDE.md`](../REVIEWER_GUIDE.md) |
| Resuming interrupted studies (`--resume`) | [`study_resume.md`](study_resume.md) |
| Adding a new model route / environment / probe | [`model_extension.md`](model_extension.md) · [`model_capability_matrix.md`](model_capability_matrix.md) · [`envs.md`](envs.md) |
| Durable runtime, execution & developer guide | [`runtime_architecture.md`](runtime_architecture.md) · [`developer_guide.md`](developer_guide.md) · [`study_maintenance.md`](study_maintenance.md) |
| Architecture review & dataset inventory (Oct 2026) | [`project_review_2026-10-05.md`](project_review_2026-10-05.md) · [`dataset_inventory_v1.json`](../data_manifests/research/dataset_inventory_v1.json) |

### Source Anchors (`src/tsfm_lab/`)

- **Research core**: `tasks/` · `data/` · `protocol/` · `core/` · `adapters/` · `evaluation/`
- **Study CLI & orchestration**: `study/`
- **Opt-in durable runtime**: `runtime/` · `execution/` · `benchmark/`
- **Electricity domain & bridges**: `domains/electricity/` · `bridges/` · `diagnostics/` · `verification/` · `_internal/`

---

## 4. Historical Phase & Freeze Records (Provenance Only)

<details>
<summary>Expand V0.8–V0.14 architecture freeze records and V1.0 Electricity A0–A7 station documents</summary>

### V1.0 Electricity Station Documents (A0–A7 Closed)

| Station | File | Status |
| :--- | :--- | :--- |
| A0/A1 scope + market calendar | [`v1.0_a_de_lu_market_scope.md`](v1.0_a_de_lu_market_scope.md) | closed |
| A2 source acquisition | [`v1.0_a_source_acquisition.md`](v1.0_a_source_acquisition.md) | closed |
| A2R raw capture | [`v1.0_a_raw_capture.md`](v1.0_a_raw_capture.md) | closed |
| A3 SMARD normalization | [`v1.0_a_smard_normalization.md`](v1.0_a_smard_normalization.md) | closed |
| A4 information-set contracts | [`v1.0_a_information_set_contracts.md`](v1.0_a_information_set_contracts.md) | core closed; exact vintage optional |
| A5 dataset freeze | [`v1.0_a_dataset_freeze.md`](v1.0_a_dataset_freeze.md) | closed |
| A6 real-data smoke | [`v1.0_a_real_data_smoke.md`](v1.0_a_real_data_smoke.md) | closed |
| A7 benchmark protocol | [`v1.0_a_benchmark_protocol.md`](v1.0_a_benchmark_protocol.md) | closed (reconstruction v2) |
| Main convergence record (2026-10-14) | [`main_convergence_2026-10-14.md`](main_convergence_2026-10-14.md) | historical |

### Frozen Pre-V1.0 Architecture Contracts

- `V0.9` Protocol / Visibility Runtime: [`v0.9_protocol_design.md`](v0.9_protocol_design.md)
- `V0.10` Durable Execution: [`v0.10_durable_execution.md`](v0.10_durable_execution.md)
- `V0.11` Evaluation OS: [`v0.11_evaluation_os.md`](v0.11_evaluation_os.md)
- `V0.12` Benchmark Control Plane: [`v0.12_benchmark_control_plane_design.md`](v0.12_benchmark_control_plane_design.md) · [`v0.12_benchmark_control_plane_freeze.md`](v0.12_benchmark_control_plane_freeze.md)
- `V0.13` Backend Runtime: [`v0.13_backend_runtime_design.md`](v0.13_backend_runtime_design.md) · [`v0.13_backend_runtime_freeze.md`](v0.13_backend_runtime_freeze.md)
- Architecture Compression Sprint: [`architecture_compression_sprint.md`](architecture_compression_sprint.md) · [`architecture_compression_freeze.md`](architecture_compression_freeze.md)
- `V0.14` External Benchmark Bridges: [`v0.14_external_benchmark_bridges_design.md`](v0.14_external_benchmark_bridges_design.md) · [`v0.14_external_benchmark_bridges_freeze.md`](v0.14_external_benchmark_bridges_freeze.md)

</details>
