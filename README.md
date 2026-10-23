# TSFM-Harness

TSFM-Harness is a **protocol-aware forecasting research harness** for comparing heterogeneous time-series systems under one explicit forecasting contract.

Its core question is not merely whether a model can produce numbers. It is whether a forecasting question can be compiled into a model-legal request and then traced into reproducible evidence without changing the task, information set, origin, target, or evaluation semantics along the way.

## Start here: one complete example

```bash
python -m pip install .
tsfm-study --demo --output .artifacts/first-demo
tsfm-study --explain .artifacts/first-demo/config.json
tsfm-study --inspect .artifacts/first-demo/study
tsfm-study --verify .artifacts/first-demo/study
```

The demo generates an editable CSV and config, runs two baselines at two origins,
and saves predictions, scores, failures and a report. It uses only core dependencies;
it downloads no data or checkpoints. Open `.artifacts/first-demo/study/report.md`.
Use `--format json` on the two view commands for exact windows, information roles,
route rejections, per-cell predictions and truth. Inspection verifies the evidence
before displaying it and adds no files to the study.

**中文完整导读：[从一个实验理解整个项目](docs/understand_project.md)。**
Read this first, then the [configuration reference](docs/research_study_entry.md).
The [documentation index](docs/index.md) distinguishes current instructions,
historical phase records and compatibility interfaces.

Use `tsfm-study --resume <directory>` to continue an interrupted study, including
mechanism requests, scoring and report finalization. Committed forecasts are reused
and recorded failures remain visible. Per-file source hashes are optional through
`--record-source`; see [restart semantics](docs/study_resume.md). A successful
replay proves saved identities, scores and denominators; it does not rerun a
checkpoint or establish scientific significance.

## Current repository truth

The authoritative delivery status is maintained in [`docs/current_status.md`](docs/current_status.md).

At the current station:

```text
V0.8–V0.14                         FROZEN
Architecture Compression Sprint    FROZEN
V1.0 Electricity A0–A6             CLOSED / GREEN
V1.0 Electricity A7                CLOSED / GREEN (reconstruction v2)
```

A7 now has [complete reconstruction v2 evidence](evidence/electricity_a7_reconstruction_v2/README.md):
two independent original-raw-file preparations, each with 2,835/2,835 computed cells
and identical complete ledgers. The [protocol](docs/v1.0_a_benchmark_protocol.md)
is unchanged; [acceptance CI](https://github.com/GXL911/TSFM-Harness/actions/runs/39723005748)
passed the Python compatibility matrix, Windows replay and installed-wheel checks.

The [next research round](docs/research_round_a7_seoul.md) also completed a real
[Seoul Bike study](evidence/research_study_seoul/README.md), with 196 formal cells,
predeclared pilot windows, three baselines and real Chronos2 predictions. Future
cyclic calendar worsened MAE by 9.38% under the same visible history. Both results
and the first environment failure are retained; no statistical significance is claimed.

The second request-native route, `timesfm3_native`, now has a pinned official-API
differential, 16 ETTh1 accuracy cells plus 7 independent mechanism requests, and
the same 196-cell Seoul study. [Results and replay](evidence/timesfm3_native_v1/README.md)
retain the negative future-calendar comparisons and model-dependent representation
effects. [Installation and capability scope](docs/timesfm3_native_research.md)
are explicit; the old `timesfm` 2.5 route remains available.
[Study resume](docs/study_resume.md) is available. The [real two-zone ENTSO-E SDAC study](evidence/research_study_entsoe/README.md) completed 140/140 cases with retained raw XML, strict native/hourly admission and model-free replay; future calendar worsened DE-LU MAE and improved FR MAE in this bounded month.

The first real request-native route, `chronos2_direct`, provides a path
for numeric past/future covariates and history visibility masks. A pinned
Chronos2 checkpoint completed 48 ETTh1 cases and a repeated run with identical
forecast artifacts. The [report and reproduction commands](docs/chronos2_native_closure.md)
include the negative calendar-covariate result and the
[replayable evidence package](evidence/native_chronos2_etth1/).
Static features and joint multi-series requests remain unsupported; this
candidate evidence does not close A7 or the broader G4 acceptance scope.

The [main convergence record](docs/main_convergence_2026-10-14.md) maps the complete
research chain, portable archive fixes and remaining acceptance gates. Historical
candidate evidence is retained byte-for-byte. The historical A7 v1 staging ledger
remains missing; the new v2 reconstruction above has its own execution identity
and complete replayable evidence, rather than claiming recovery of that ledger.

## Choose one of three paths

### 1. Researcher path — default

Use this for ordinary forecasting research, model comparison, and electricity-market experiments.

```text
Dataset
→ Task / Availability
→ Protocol / ForecastRequest
→ Model Adapter
→ ForecastResult
→ Metrics
```

The protocol layer builds the exact model-legal `ForecastRequest`: future ground truth is structurally absent, feature roles are explicit, and availability masks encode what the model may legally see.

For a complete CSV research study, use the [configuration-driven study entry](docs/research_study_entry.md): data, tasks, models and comparisons produce saved predictions, metrics, failure lists and a replayable report. This report workflow composes the durable mechanisms below and automatically reuses model sessions across windows:

The same entry supports separately frozen [mechanism probes](examples/studies/ett_mechanism_probes_v1.json). Their forecasts, failures and checks are replayable and excluded from accuracy scoring. The historical ETT workflow is now a read-only archive verifier.

```bash
tsfm-study --config examples/studies/minimal.json \
  --data-root /path/to/data --output .artifacts/my-study
tsfm-study --verify .artifacts/my-study
```

The single-request API remains available:

```python
from tsfm_lab import forecast_request

result = forecast_request(
    request,
    model_name="last_value",
)
```

This path deliberately does **not** require a `ForecastJob`, disk-backed run store, `RunEvent` stream, `EvaluationEvidence`, `AcceptancePolicy`, or `ComparisonSet`.

### 2. Advanced reproducibility path — opt in when the workload needs it

Use this when at least one of the following is true:

- a run is expensive enough that crash recovery matters;
- models live in different Python/Conda environments;
- a long rolling-origin experiment must resume safely;
- incomplete cells must remain explicit;
- results are intended for a formal benchmark, paper table, or externally reviewed evidence package.

```text
ForecastRequest
→ ForecastJob
→ ExecutionProvider
→ RunEvent / JobCommitted
→ canonical ForecastResult artifact
→ EvaluationEvidence
→ ExperimentEvidence
→ Acceptance / Comparison
```

The advanced path does not define a different forecasting problem. It adds recovery, provenance, completeness, and comparability around the same request/result semantics.

### 3. Legacy compatibility path — narrow and intentionally noncanonical

The original target-only matrix API remains available for smoke tests and simple target-only studies:

```python
from tsfm_lab import forecast_values

point, quantiles = forecast_values(
    X,
    quantiles=[0.1, 0.5, 0.9],
    pred_len=24,
    model_name="last_value",
)
```

```text
X[T,F] → point[H,F] + quantiles[Q,H,F]
```

This path is allowed only when the richer protocol semantics can be represented exactly. `ForecastRequest.legacy_target_matrix()` fails closed if projection would silently discard covariates, static features, or availability masks.

**Legacy compatibility is an API convenience, not a second source of semantic truth.**

## The small semantic core

A maintainer should first understand these concepts:

```text
Dataset
Task
Availability
Origin
ForecastWindow
ForecastRequest
ForecastResult
Evaluation
```

For advanced reproducibility, then add:

```text
ForecastJob
Run / Commit
Experiment
```

For the electricity domain, then add:

```text
ElectricityMarketScope
DayAheadDecision
Information Contract
Dataset Freeze
```

The model is a **system under test**. It does not own task semantics, origin selection, leakage policy, market calendar, or evaluation definitions.

Important invariants include:

- `ForecastWindow != ForecastRequest`: evaluation truth may exist in the control plane but future targets are structurally absent from the model-visible request.
- `Dataset != InformationSet`: a retrospective column existing in a dataframe does not prove it was available at the forecast origin.
- `ProviderSuccess != JobCommitted` and `ForecastCompleted != JobCommitted`: durable event-backed commit defines execution truth.
- `Evidence != Acceptance`: evidence records what happened; a separate versioned policy decides whether it is admissible for comparison.
- `Claim <= Evidence`: electricity information-set claims may not exceed the source/vintage evidence supporting them.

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
    └── electricity/ # market/data/information/compiler semantics
```

### Advanced reproducibility infrastructure

```text
src/tsfm_lab/
├── runtime/        # ForecastJob, RunEvent, RunState, FileRunStore
├── execution/      # provider-neutral physical execution and isolation
└── benchmark/      # experiment intent, completeness, acceptance, comparison
```

### Optional integration and diagnostics

```text
src/tsfm_lab/
├── study/          # configurable research orchestration/report/replay; no new semantic truth
├── bridges/        # external benchmark translators; noncanonical
├── diagnostics/    # synthetic and bounded real-data workflows/probes; noncanonical
├── verification/   # backend/checkpoint checks; noncanonical
└── _internal/      # shared technical mechanisms, never domain truth
```

## Electricity direction

The current real-data chain is:

```text
Official source bytes
→ Source contract / raw capture
→ Physical market calendar
→ Information-set evidence contract
→ Source-specific normalization
→ Immutable dataset freeze
→ Day-ahead decision
→ ForecastRequest
→ Real-data runtime/evaluation smoke
```

A0–A6 are closed. A7 must turn the representative smoke cases into one frozen rolling-origin benchmark contract while preserving physical 23/24/25-hour and 92/96/100-quarter-hour market days.

The generic fixed-horizon `RollingOriginProtocol` must remain generic. Electricity-specific daily-origin enumeration belongs under `domains/electricity/` and must compile back into the same canonical `ForecastRequest` contract rather than teaching the generic protocol about SDAC, bidding zones, or DST topology.

## Complexity budget

From V1.0 onward:

```text
No concrete workload pain
        ↓
No new infrastructure
```

Concretely:

- no new abstraction without a second real implementation or semantic invariant;
- no storage-backend rewrite without measured filesystem/throughput pain;
- no new event without a demonstrated recovery or correctness requirement;
- no new governance rule without a real benchmark acceptance need;
- no new model capability taxonomy before real adapters require it.

The goal is not to make the repository look like a production platform. The goal is to keep **research correctness high while operational machinery stays optional and hidden until needed**.

## Reading paths

- Current delivery truth: [`docs/current_status.md`](docs/current_status.md)
- Researcher first read: this README, then [`docs/forecast_semantics.md`](docs/forecast_semantics.md)
- Electricity A7 boundary: [`docs/v1.0_a_benchmark_protocol.md`](docs/v1.0_a_benchmark_protocol.md)
- Documentation index: [`docs/index.md`](docs/index.md)
- Durable runtime / benchmark path: [`docs/runtime_architecture.md`](docs/runtime_architecture.md) and [`docs/developer_guide.md`](docs/developer_guide.md)
- Architecture review: [`REVIEWER_GUIDE.md`](REVIEWER_GUIDE.md)
- Project direction, refactor priorities and dataset coverage: [`docs/project_review_2026-10-05.md`](docs/project_review_2026-10-05.md) — review recommendations, not acceptance of future work.
- Historical V0.x and freeze documents are retained as design provenance; use `docs/current_status.md` rather than a historical phase label to determine current delivery status.
