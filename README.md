# TSFM-Harness

TSFM-Harness is a **protocol-aware, reproducible, durable forecasting runtime** for comparing heterogeneous time-series systems under one explicit forecasting contract.

The project is no longer organized around “how many TSFM adapters can run.” Its core question is:

> Can the same forecasting problem be materialized without leakage, executed through different model/runtime routes, committed durably, evaluated reproducibly, and compared only when the resulting evidence is complete and compatible?

## Core mental model

A maintainer should be able to understand the project through ten concepts:

```text
Dataset
   ↓
Task + Protocol
   ↓
Request
   ↓
Job
   ↓
Provider
   ↓
Run / Commit
   ↓
Forecast
   ↓
Evaluation
   ↓
Experiment Evidence
```

In source terms:

```text
ForecastDataset
  → ForecastTaskSpec + RollingOriginProtocol
  → ForecastRequest
  → ForecastJob
  → ExecutionProvider
  → RunEvent / JobCommitted
  → canonical ForecastResult artifact
  → EvaluationEvidence
  → ExperimentPlan / ExperimentEvidence / AcceptanceReport
```

External benchmark bridges sit **before** this chain as optional translators. They do not add an eleventh canonical concept or become a new source of truth.

The model is a **system under test**. It does not own task semantics, origin selection, leakage policy, durable commit, evaluation policy, or benchmark comparability.

## Canonical truths

| Question | Canonical owner |
|---|---|
| What data/schema revision is this? | `DatasetSpec` / `ForecastDataset` |
| What forecasting problem is being asked? | `ForecastTaskSpec` |
| What may the model legally see? | `ForecastRequest` |
| What semantic computation is intended? | `ForecastJob.job_id` |
| What actually happened and committed? | ordered `RunEvent` stream |
| What bytes are the normalized forecast? | `core.forecast_artifact` |
| What did the committed forecast score? | `MetricRecord` / `EvaluationEvidence` |
| What experiment was intended? | `ExperimentPlan` |
| How completely was it resolved? | `ExperimentEvidence` |
| Is that evidence acceptable/comparable? | `AcceptanceReport` / `ComparisonSet` |

The machine-readable registry is [`docs/architecture_truth_registry.json`](docs/architecture_truth_registry.json).

## Cross-cutting invariants

```text
Correctness
+ Leakage Safety
+ Recovery
+ Reproducibility
+ Completeness
+ Comparability
+ Provenance
```

Important concrete rules include:

- `ForecastWindow != ForecastRequest`: evaluation targets may exist in the control/evaluation plane but are structurally absent from model-visible requests.
- `Provider success != JobCommitted`: provider returns are transient effects; V0.10 `RunEvent` truth owns durable success.
- `ForecastCompleted != JobCommitted`: completed inference remains recoverable until its artifact and commit fact are durable.
- `Evidence != Acceptance`: observed evidence is immutable input to a separate acceptance policy.
- `Benchmark != Experiment`: benchmark identity is model-independent; changing the SUT must not change benchmark identity.
- execution providers implement a plan; they do not define the experiment.
- external benchmark bridges translate exactly representable definitions and fail closed on semantic gaps.

## Architecture status

| Layer | Version | Status |
|---|---:|---|
| Semantic / task contract | V0.8 | FROZEN |
| Protocol / visibility runtime | V0.9 | FROZEN |
| Durable execution truth | V0.10 | FROZEN |
| Evaluation OS | V0.11 | FROZEN |
| Benchmark control plane | V0.12 | FROZEN |
| Backend / execution-provider runtime | V0.13 | FROZEN |
| Architecture Compression Sprint | architecture/compression-sprint-v1 | FROZEN |
| External benchmark bridges | V0.14 | FROZEN |
| Electricity day-ahead domain harness | V1.0 | NEXT |

The compression sprint reduced accidental complexity without changing the semantic chain. V0.14 then added an optional, noncanonical translation boundary for FEV and GIFT-Eval definitions while preserving the frozen Task / Protocol / Evaluation / Benchmark owners. See [`docs/v0.14_external_benchmark_bridges_freeze.md`](docs/v0.14_external_benchmark_bridges_freeze.md).

## Source map

```text
src/tsfm_lab/
├── tasks/          # dataset/task/availability semantics
├── data/           # canonical ForecastDataset
├── protocol/       # origins, windows, model-visible requests
├── core/           # ForecastResult, semantics, forecast artifact codec
├── runtime/        # ForecastJob, RunEvent, RunState, FileRunStore
├── execution/      # provider-neutral physical execution
├── evaluation/     # committed-forecast evaluation and evidence
├── benchmark/      # experiment intent, resolution, acceptance, comparison
├── adapters/       # backend-specific model projections
├── bridges/        # external benchmark translators; noncanonical
├── diagnostics/    # synthetic diagnostic workflows; noncanonical
├── verification/   # backend/checkpoint verification; noncanonical
└── _internal/      # shared technical mechanisms, not domain truth
```

Dependency direction is intentionally constrained. In particular:

```text
execution -X→ benchmark
execution -X→ evaluation
bridges   -X→ execution/runtime/external benchmark runtimes
benchmark orchestration → execution
bridges → task/protocol/evaluation/benchmark definitions
```

CI contains architecture guards for these boundaries.

## External benchmark bridges

V0.14 exposes a deliberately narrow bridge API:

```text
FEV metadata
   ↓ exact representability checks
bridge_fev_task(...)
   ↓
BenchmarkCaseSpec + BridgeProvenance

GIFT-Eval normalized config
   ↓ exact WQL profile
bridge_gift_eval_wql_case(...)
   ↓
BenchmarkCaseSpec + BridgeProvenance
```

The frozen bridge contract is conservative:

- FEV MAE is exact; RMSE is exact only for univariate targets.
- FEV point-only tasks, timestamp cutoffs, nonrepresentable context ranges, MASE, WQL, and unsupported metric semantics fail closed.
- GIFT-Eval has one exact internal `MeanWeightedSumQuantileLoss` profile using quantiles 0.1–0.9.
- GIFT-Eval `MASE[0.5]` and other forecast-type-specific leaderboard metrics are not claimed as internal equivalents.
- multivariate GIFT-Eval cases require explicit stable target-column names.
- GIFT-Eval submission metadata/result rows may be validated externally, but those rows never become internal `EvaluationEvidence` or `ExperimentEvidence`.

The bridge package adds no mandatory `fev`, `gift_eval`, GluonTS, or `datasets` dependency.

## Canonical runtime vs compatibility API

The current architecture has a canonical runtime and a deliberately retained lightweight compatibility surface.

### Canonical runtime

For protocol-safe experiments, start with the semantic layers rather than a raw matrix:

```text
ForecastDataset
→ ForecastTaskSpec
→ RollingOriginProtocol
→ ForecastRequest
→ ForecastJob
→ ExecutionCoordinator
→ EvaluationEvidence
→ ExperimentEvidence
```

See [`docs/runtime_architecture.md`](docs/runtime_architecture.md) and [`docs/developer_guide.md`](docs/developer_guide.md).

### Lightweight compatibility API

The original array interface remains useful for adapter smoke tests and quickstarts:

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

`forecast_zero_shot(...)`, `forecast_values(...)`, `evaluation.metrics`, and `evaluation.split` are **compatibility / diagnostic APIs**. They do not define V0.9 protocol truth, V0.10 execution truth, V0.11 evaluation truth, or V0.12 benchmark truth.

## Backend routes

Current routes include three non-trained controls and five TSFM adapter routes:

```text
last_value
seasonal_naive
moving_average
chronos2
chronos2_direct
timesfm
moirai2
toto2
```

Adapter-specific semantics and environment requirements are documented separately:

- [`docs/forecast_semantics.md`](docs/forecast_semantics.md)
- [`docs/model_capability_matrix.md`](docs/model_capability_matrix.md)
- [`docs/envs.md`](docs/envs.md)
- [`docs/REAL_BACKEND_VERIFICATION.md`](docs/REAL_BACKEND_VERIFICATION.md)

Backends may require separate Python environments. V0.13 supports provider-neutral in-process and Python-subprocess execution; an explicit Python executable can point at a venv/Conda environment without making an environment manager part of the core contract.

## Diagnostics and verification are not benchmark truth

Synthetic fake-holdout artifacts live under the **diagnostics** concern. They are useful for regression checks, adapter wiring, and semantic inspection, but they are not a real-data leaderboard or canonical benchmark truth.

Real package/checkpoint smoke manifests live under **verification**. They establish backend/environment facts; they are not `EvaluationEvidence` or `ExperimentEvidence`.

External benchmark bridge provenance is also noncanonical. It records where an imported definition came from but never replaces internal task/protocol/evaluation/benchmark fingerprints.

## Development gates

Core checks run on Python 3.10, 3.11, and 3.12:

```bash
pytest -q
python scripts/validate_reference_results.py
python scripts/validate_evidence.py
ruff check .
```

Before adding a new abstraction, ask:

1. Does it represent a genuinely distinct semantic invariant?
2. Can an existing abstraction express the requirement without semantic loss?
3. Does it introduce a new source of truth?
4. Does it violate the dependency direction?
5. Can a maintainer locate the change within one semantic layer?

## Reading paths

- 10-minute review: [`REVIEWER_GUIDE.md`](REVIEWER_GUIDE.md)
- Current architecture: [`docs/runtime_architecture.md`](docs/runtime_architecture.md)
- Maintainer workflow: [`docs/developer_guide.md`](docs/developer_guide.md)
- Documentation index: [`docs/index.md`](docs/index.md)
- V0.14 freeze record: [`docs/v0.14_external_benchmark_bridges_freeze.md`](docs/v0.14_external_benchmark_bridges_freeze.md)
- V0.14 design/process contract: [`docs/v0.14_external_benchmark_bridges_design.md`](docs/v0.14_external_benchmark_bridges_design.md)
- Compression freeze record: [`docs/architecture_compression_freeze.md`](docs/architecture_compression_freeze.md)
- Frozen version contracts: `docs/v0.9_*` through `docs/v0.14_*`

Historical design/process documents remain intentionally preserved. Current-entry documents and freeze records describe the architecture as it exists now.
