# TSFM-Harness

**A leakage-safe, contract-driven evaluation and ablation harness for Time-Series Foundation Models (TSFMs).**

TSFM-Harness compiles an explicit forecasting problem into model-legal requests, evaluates classical baselines and pretrained foundation models (Chronos-2, TimesFM-3, Moirai-2, Toto-2) under one shared contract, and seals every input, prediction, score, and failure denominator for **model-free offline replay**.

> **中文完整导读**：[从一个实验理解整个项目 (`docs/understand_project.md`)](docs/understand_project.md) · **Authoritative Delivery Status**：[`docs/current_status.md`](docs/current_status.md)

---

## Featured Research Finding: Why Do Known-Future Covariates Hurt TSFMs?

Under ideal Bayes risk, adding known-future covariates should never worsen expected error. Across controlled, leakage-safe evaluations on **Chronos-2** and **TimesFM-3** (with identical history windows and offline-replayable bundles), we observed systematic **covariate negative transfer** that depends jointly on **model × representation × market regime**:

| Controlled Study (All Offline-Replayable) | Baseline (Target-Only) | + Known-Future Calendar | Observed Shift |
| :--- | :---: | :---: | :--- |
| **Seoul Bike Demand** — Chronos-2 (`cyclic sin/cos`) | `101.23` MAE | `110.72` MAE | **`+9.38%` worse** (one-hot moved opposite to TimesFM-3) |
| **Seoul Bike Demand** — TimesFM-3 (`cyclic sin/cos`) | `130.93` MAE | `133.71` MAE | **`+2.13%` worse** (one-hot vs. cyclic diverged across models) |
| **ENTSO-E SDAC 15min (DE-LU)** — Chronos-2 | Target-only | + Future calendar | **`+7.74% / +8.70%` worse** across resolution slices |
| **ENTSO-E SDAC 15min (FR)** — Chronos-2 | Target-only | + Future calendar | **`-1.69% / -4.65%` better** under the identical design |
| **ETTh1 / ETTh2 Differential** — Chronos-2 vs. Official FEV | 144/144 cells | Official FEV ref | **`4.44e-16` max numerical diff** (exact parity) |

> **Core takeaway**: *"Adding known-future covariates changes TSFM outputs, but does not reliably improve accuracy"* — motivating systematic mechanistic diagnostics of covariate representations and safe test-time gating.

---

## Why TSFM-Harness?

Many time-series benchmarks silently leak future information, silently drop exogenous covariates inside wrappers, misalign daylight-saving (23/25h) or multi-frequency (60m→15m) calendars, or omit failed runs from the denominator. TSFM-Harness enforces four invariants by construction:

1. **Leakage-Safe by Construction (`ForecastWindow != ForecastRequest`)**: Evaluation ground truth stays in the control plane; future targets are structurally absent from model-visible requests, and feature roles (`past_only`, `past_future`, `static`) plus visibility masks are explicit.
2. **Fail-Closed Adapter Contracts**: Before loading a heavy checkpoint, adapters declare exact capabilities. Unsupported covariates, masks, or target structures fail closed explicitly—never silently dropped—and remain visible in the denominator.
3. **Model-Free Offline Verification (`tsfm-study --verify`)**: Every study seals raw inputs, frozen plans, predictions, scores, and execution events into a portable archive. Anyone can re-verify identities, scores, and failure counts with **core dependencies only** (no PyTorch, checkpoints, or network).
4. **Crash-Safe Resumption & Physical Market Calendars**: Long runs resume cleanly via `tsfm-study --resume`, and an optional electricity domain frontend handles real European power market topology (23/24/25h & 92/96/100 quarter-hour DST days, ENTSO-E SDAC auction sequences).

---

## 30-Second Quickstart (No Weights, No Network)

Requires Python `3.10–3.12` (recommended inside a clean virtual environment so `pyproject.toml` dependency pins such as `pandas<3.1` are respected):

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows:     .venv\Scripts\Activate.ps1

python -m pip install .
tsfm-study --demo --output .artifacts/first-demo
tsfm-study --explain .artifacts/first-demo/config.json
tsfm-study --inspect .artifacts/first-demo/study
tsfm-study --verify .artifacts/first-demo/study
```

`--demo` generates an editable CSV and config, runs classical baselines across two origins, and writes predictions, metrics, failure records, and `.artifacts/first-demo/study/report.md`. Use `--format json` on `--explain` / `--inspect` for exact window slices, feature roles, and per-cell predictions.

---

## Completed Empirical Studies (All Offline-Replayable)

Every study below was pre-registered before inference and ships with a self-contained replay archive under [`evidence/`](evidence/). All results are descriptive observations under bounded windows (no universal mechanism or statistical significance is claimed).

| Study | Domain & Scope | Models Evaluated | Key Verified Finding | Model-Free Replay Command |
| :--- | :--- | :--- | :--- | :--- |
| **[ETTh1 / ETTh2](evidence/research_study_ett/README.md)** | 144/144 cells, official FEV differential (18 groups) | Chronos-2 (`chronos2_direct`) + baselines | Matches official **FEV** evaluation summary to **`4.44e-16`** max diff; retains initial offline failure denominator (`112 failed / 32 evaluated`) | `python scripts/verify_forecast_study_bundle.py evidence/research_study_ett/study.tar.gz` |
| **[Seoul Bike Demand](evidence/research_study_seoul/README.md)** & **[TimesFM-3 Matched Study](evidence/timesfm3_native_v1/README.md)** | 196/196 formal cells (28 origins × 7 conditions, non-energy) + 16 ETTh1 cells + 7 mechanism probes | **Chronos-2** & **TimesFM-3** (`timesfm3_native`) + 3 baselines | Adding future cyclic calendar under identical history **worsened MAE**: Chronos-2 `+9.38%` (`101.23 → 110.72`), TimesFM-3 `+2.13%` (`130.93 → 133.71`); one-hot encoding moved the two models in **opposite directions** | `python scripts/verify_forecast_study_bundle.py evidence/research_study_seoul/study.tar.gz`<br>`python scripts/verify_forecast_study_bundle.py evidence/timesfm3_native_v1/seoul.tar.gz` |
| **[ENTSO-E Two-Zone SDAC](evidence/research_study_entsoe/README.md)** | Real Oct 2025 DE-LU & FR raw XML (`2,980` PT15M / `745` hourly intervals incl. 100-step DST day), 140/140 cells | Chronos-2 + 3 baselines | Native 15min captures **199 (DE-LU)** and **63 (FR)** negative-price intervals (**16 / 10 hidden** by hourly averages); future calendar worsened DE-LU (`+7.74%` / `+8.70%`) and improved FR (`-1.69%` / `-4.65%`) | `tsfm-entsoe --verify-evidence evidence/research_study_entsoe` |
| **[DE-LU H60→M15 Reference](evidence/electricity_a7_reconstruction_v2/README.md)** | 945 delivery days (`625` H60 + `320` M15, `45,719` MTUs), 2,835/2,835 cells | Daily/weekly seasonal naive & last-value | Byte-identical across two independent raw-file runs; duration-weighted MAE `27.67` (daily seasonal) vs. `33.21` (weekly) vs. `34.02` (last-value) | `python scripts/run_de_lu_baseline_benchmark.py --verify evidence/electricity_a7_reconstruction_v2/benchmark.tar.gz` |

> **Core takeaway across studies**: *"Adding known-future covariates changes TSFM outputs, but does not reliably improve accuracy"*—the effect is strongly **model × representation × regime dependent**.

---

## Supported Routes & Capability Scope

Foundation-model backends have conflicting upstream dependencies (e.g., `transformers 4.x` vs. `5.x`) and are installed as isolated optional extras defined in [`pyproject.toml`](pyproject.toml) and [`constraints/`](constraints/).

| Route | Family | Native Covariates (Past / Future) | History Mask | Quantiles / Point Semantics | Verification Status |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `last_value`, `seasonal_naive`, `moving_average` | Classical baselines | No (target-only) | No | Residual quantiles / point | Core CI (600+ tests) |
| `chronos2_direct` | Chronos-2 (native) | Yes (numeric) | Yes | Native quantiles / `q0.5` median | Pinned CPU studies (ETT, Seoul, ENTSO-E) |
| `timesfm3_native` | TimesFM 3.0.2 (native) | Yes (numeric) | NaN interp. | 9 deciles / `q0.5` median | Pinned CPU studies + official API diff |
| `timesfm` | TimesFM 2.5 (Transformers) | Target-only route | No | Native quantiles | Checkpoint smoke verified |
| `chronos2`, `moirai2`, `toto2` | Additional TSFM adapters | Route-specific (fail-closed) | Route-specific | Route-specific | Isolated env smoke verified |

See [`docs/model_capability_matrix.md`](docs/model_capability_matrix.md) and [`docs/envs.md`](docs/envs.md) for exact environment pins and capability boundaries.

---

## Architecture Overview

### Default Researcher Path

Most users interact only with the configuration-driven CLI (`tsfm-study`) or single-request Python API (`forecast_request`):

```mermaid
flowchart LR
  A[CSV / Market Data + Config] --> B[Task & Availability Contract]
  B --> C[ForecastRequest<br/>Future Targets Stripped]
  C --> D[Fail-Closed Adapter Check<br/>& Model Session]
  D --> E[ForecastResult<br/>Canonical Point & Quantiles]
  E --> F[Independent Evaluation<br/>& Replayable Report]
```

```bash
# Run a custom study and verify its archive
tsfm-study --config examples/studies/minimal.json \
  --data-root /path/to/data --output .artifacts/my-study
tsfm-study --verify .artifacts/my-study

# Resume an interrupted study without recomputing committed cells
tsfm-study --resume .artifacts/my-study
```

```python
from tsfm_lab import forecast_request

result = forecast_request(request, model_name="last_value")
```

### Package Map

| Layer | Packages (`src/tsfm_lab/`) | Responsibility |
| :--- | :--- | :--- |
| **Semantic Core** (~1.9k LOC) | `tasks/`, `data/`, `protocol/`, `core/` | Dataset/task specs, rolling-origin windows, leakage-free `ForecastRequest`, canonical `ForecastResult` |
| **Models & Evaluation** | `adapters/`, `evaluation/` | Fail-closed model adapters, micro/macro aggregation, proper scoring & metric provenance |
| **Study Orchestration** | `study/` | Config compiler (`tsfm-study`), `--explain` / `--inspect` / `--verify` / `--resume`, mechanism probes |
| **Durable Runtime (Opt-In)** | `runtime/`, `execution/`, `benchmark/` | Event-sourced `JobCommitted` ledger, crash recovery, subprocess isolation, acceptance governance |
| **Domain Frontend & Bridges** | `domains/electricity/`, `bridges/`, `diagnostics/` | European power market DST/SDAC calendar compiler (`tsfm-entsoe`), external benchmark translators (FEV) |

A narrow legacy matrix API (`forecast_values(X, quantiles, pred_len, model_name=...)`) remains available for target-only smoke tests and fails closed if richer covariates or masks would be lost.

---

## Testing & Verification

```bash
# Run the full test suite (600+ tests) and linter inside your dev venv
python -m pip install -e ".[dev]"
pytest -q
ruff check .

# Run repository evidence & reference validators
python scripts/validate_reference_results.py
python scripts/validate_evidence.py
python scripts/validate_electricity_evidence.py
```

CI (`.github/workflows/ci.yml`) validates Python `3.10 / 3.11 / 3.12` on Linux plus Windows archive replay and out-of-tree wheel installation.

---

## Scope & Known Limitations

- **Structural vs. Upstream Leakage Boundary**: `ForecastRequest` structurally strips future targets from model-visible payloads and enforces explicit feature roles (`past_only`, `past_future`, `static`). However, preventing *indirect* upstream leakage (e.g., revised historical weather series or globally fitted scalers created before ingestion) still requires clean point-in-time source timestamps.
- **Descriptive Empirical Scope**: Completed studies above are bounded multi-origin evaluations with full offline replay. Paired moving-block bootstrap confidence intervals, Diebold-Mariano significance tests, and strong tabular baselines (Ridge / LightGBM) under matched latency budgets are tracked as next-phase extensions.

---

## Documentation Guide

- **Chinese Walkthrough (Start Here)**: [`docs/understand_project.md`](docs/understand_project.md)
- **Study Configuration & CLI Reference**: [`docs/research_study_entry.md`](docs/research_study_entry.md) · [`docs/study_resume.md`](docs/study_resume.md)
- **Forecast Semantics & Model Extension**: [`docs/forecast_semantics.md`](docs/forecast_semantics.md) · [`docs/model_extension.md`](docs/model_extension.md)
- **Architecture & Reviewer Guide**: [`REVIEWER_GUIDE.md`](REVIEWER_GUIDE.md) · [`docs/runtime_architecture.md`](docs/runtime_architecture.md)
- **Current Status & Full Index**: [`docs/current_status.md`](docs/current_status.md) · [`docs/index.md`](docs/index.md)
