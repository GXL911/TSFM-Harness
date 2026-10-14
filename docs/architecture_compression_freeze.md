# Architecture Compression Freeze

## Status

```text
Architecture Compression Sprint: FROZEN
Branch: architecture/compression-sprint-v1
Semantic baseline: 5948bda64b7603064e061fb892ce9eb36f118e0c
Last code-changing closure SHA: fe63931036005ee009822ebeb5bd761a1ef71c98
Freeze declaration SHA: e48ca8cb3337e33348568747c0491f962e0fcbb1
Freeze declaration CI: #167 (success)
Next architecture phase: V0.14 External Benchmark Bridges
```

This document is the authoritative closure record for the Architecture Compression Sprint.

`docs/architecture_compression_sprint.md` remains unchanged as the historical **process contract**: it records how C0–C8 were defined and executed at the time. This file records the final result after those gates closed.

## 1. What was frozen

The sprint preserved the V0.8–V0.13 semantic architecture:

```text
Dataset
  → Task + Protocol
  → ForecastRequest
  → ForecastJob
  → ExecutionProvider
  → RunEvent / JobCommitted
  → canonical ForecastResult artifact
  → EvaluationEvidence
  → ExperimentEvidence
  → Acceptance / Comparison
```

It did not add a new forecasting model family, metric family, execution-provider family, external benchmark bridge, or electricity-market domain contract.

The semantic baseline was the frozen V0.13 commit:

```text
5948bda64b7603064e061fb892ce9eb36f118e0c
```

The last commit that changed Python implementation during compression was:

```text
fe63931036005ee009822ebeb5bd761a1ef71c98
refactor(core): close compression regression gates
```

The docs-only C8 declaration commit was:

```text
e48ca8cb3337e33348568747c0491f962e0fcbb1
docs(architecture): declare compression sprint frozen
```

That declaration commit passed the final freeze gate in CI #167. The implementation freeze remains rooted at the code-closure SHA above; this file records the verified declaration metadata.

## 2. Closed gates

| Gate | Result |
|---|---|
| C0 Baseline / Truth Registry | Closed |
| C1 Mechanism Dedup | Closed |
| C2 Dependency Repair | Closed |
| C3 Legacy Demotion | Closed |
| C4 Public Surface Compression | Closed |
| C5 Documentation Realignment | Closed |
| C6 Golden Path | Closed |
| C7 Regression Closure | Closed |
| C8 Compression Freeze | Closed |

## 3. Canonical ownership after compression

The governing rules are:

```text
one semantic truth      → one owner
one technical mechanism → one implementation
```

Important ownership results:

```text
forecast artifact bytes      → tsfm_lab.core.forecast_artifact
canonical JSON / SHA helpers  → tsfm_lab._internal.canonical
durable immutable file I/O   → tsfm_lab._internal.durable_io
benchmark plan dispatch       → tsfm_lab.benchmark.dispatch
synthetic fake holdout        → tsfm_lab.diagnostics
backend smoke verification    → tsfm_lab.verification
```

Compatibility shims remain where removal would create unnecessary breakage, but they are not canonical owners.

## 4. Dependency result

The important forbidden reverse edges are now explicit and regression-tested:

```text
execution -X→ benchmark
execution -X→ evaluation
runtime   -X→ benchmark
runtime   -X→ evaluation
protocol  -X→ runtime
protocol  -X→ evaluation
protocol  -X→ benchmark
```

Benchmark orchestration may depend on execution and evaluation; execution does not understand benchmark plans.

## 5. Public-surface result

Package-level facades were compressed into first-read architecture surfaces while retaining temporary compatibility attributes outside canonical `__all__` exports.

Frozen first-read export counts at C4 closure:

```text
benchmark.__all__   = 15
evaluation.__all__  = 10
execution.__all__   = 8
```

Internal dataclasses, status enums, codec details, and error taxonomies remain available from their owning submodules when they are genuinely needed.

## 6. Golden Path closure

`tests/test_golden_path.py` now exercises one canonical chain:

```text
Tiny Dataset
  → ForecastTaskSpec
  → RollingOriginProtocol
  → ExperimentPlan
  → ForecastJob
  → InProcessProvider
  → JobCommitted
  → EvaluationRequest / EvaluationEvidence
  → ExperimentEvidence
  → AcceptanceReport
```

The Golden Path intentionally keeps ground truth in `ForecastWindow` / `EvaluationTarget` and verifies that it is structurally absent from model-visible `ForecastRequest`.

It also exposed a real cross-layer defect during C6: the legacy target-only array projection discarded canonical feature names, causing committed `ForecastResult.feature_names` to diverge from `ForecastRequest.target_columns` and Evaluation to fail closed.

That defect was repaired at:

```text
bde52bfa3d7205a6e07ec747db313ef81fbbd96f
fix(execution): preserve request target feature identity
```

The fix preserves the strict Evaluation identity check. Representation loss is repaired at the execution/adapter seam rather than weakening evaluation correctness.

## 7. Regression closure

C7 froze the important compatibility and architecture gates, including:

- deterministic request / route / runtime-policy / job / event identities;
- canonical forecast artifact bytes and SHA-256 digest;
- dependency-direction guards;
- current truth-registry owners;
- public facade `__all__` surfaces;
- compatibility API classification;
- legacy adapter behavior where intentionally retained;
- leakage-safe request boundaries;
- durable commit / replay semantics;
- experiment evidence, acceptance, and comparability boundaries.

The final code-changing closure commit passed CI on Python 3.10, 3.11, and 3.12 in workflow run #166, including unit tests, synthetic diagnostic validation, accepted runtime evidence validation, and Ruff.

The docs-only freeze declaration commit `e48ca8cb3337e33348568747c0491f962e0fcbb1` passed the final declaration gate in CI #167 on Python 3.10, 3.11, and 3.12. Every matrix job completed unit tests, synthetic diagnostic validation, accepted runtime evidence validation, and Ruff successfully.

## 8. What remains intentionally noncanonical

The following remain useful but do not define current semantic truth:

```text
raw X[T,F] forecast compatibility API
evaluation.metrics / evaluation.split simple diagnostics
synthetic fake-holdout reference workflow
backend package/checkpoint verification manifests
presentation summaries / Markdown tables
```

Their eventual deletion or API deprecation is a separate compatibility decision and must not be disguised as architecture compression.

## 9. Freeze rule for future work

After this freeze, do not reopen compression merely because two files look similar or because a helper could be made more generic.

A future change to a frozen layer requires one of:

1. a demonstrated correctness bug;
2. an explicit semantic migration;
3. a concrete V0.14+ requirement that cannot be expressed by the current contract.

In particular, future work must preserve:

```text
ForecastWindow != ForecastRequest
ProviderSuccess != JobCommitted
ForecastCompleted != JobCommitted
Evidence != Acceptance
Benchmark != Experiment
```

and the canonical direction:

```text
Task
→ Protocol
→ Request
→ Job
→ Execution / Commit
→ Evaluation
→ Experiment Evidence
→ Acceptance / Comparison
```

## 10. Handoff to V0.14

The next architecture phase is:

```text
V0.14 — External Benchmark Bridges
```

A bridge should translate an external benchmark/task definition into the existing canonical task/protocol/evaluation contracts. It must not bypass information-availability rules, invent a second execution truth, or score ephemeral provider returns outside durable evaluation.

V0.14 should begin on a new branch from the frozen compression branch after this metadata-only closure record.
