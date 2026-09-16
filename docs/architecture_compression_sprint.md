# Architecture Compression Sprint

## Status

This document establishes the non-functional architecture-compression phase that follows the frozen V0.13 backend runtime.

Frozen semantic baseline:

```text
branch: architecture/v0.13-backend-runtime
commit: 5948bda64b7603064e061fb892ce9eb36f118e0c
message: docs(execution): freeze V0.13 backend runtime
```

The compression branch starts from that exact commit:

```text
architecture/compression-sprint-v1
```

No V0.14 feature work belongs in this sprint until the gates below are closed.

## Goal

The goal is not to minimize line count or class count. The goal is to make the frozen semantic architecture maintainable by human engineers without changing its meaning.

The sprint is successful when all three questions can be answered `yes`:

1. Can a strong engineer explain the canonical core in about 30 minutes?
2. Can a normal change be localized to one semantic layer?
3. Is every canonical truth implemented exactly once, with other representations clearly identified as projections, diagnostics, compatibility surfaces, or presentation?

## Non-goals

The sprint must not:

- add new metrics;
- add new forecasting models;
- add Conda/container/GPU execution providers;
- add external benchmark bridges;
- add electricity-market domain semantics;
- redesign V0.8-V0.13 semantic contracts merely to reduce file count;
- merge distinct semantic invariants such as `ForecastWindow` and `ForecastRequest`;
- rewrite fingerprints without proving byte-for-byte compatibility where identities are frozen.

## Canonical mental model

Maintenance documentation should lead with ten concepts only:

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
Experiment
```

Internal helper types may be more numerous, but they must map back to this mental model.

## Canonical dependency direction

Target package-level dependency direction:

```text
                         core
                       ↙      ↘
                    tasks    adapters
                      ↓         │
                     data       │
                      ↓         │
                   protocol     │
                      ↓         │
                    runtime ◄───┘
                      │
               ┌──────┴──────┐
               ↓             ↓
           execution      evaluation
               │             │
               └──────┬──────┘
                      ↓
                  benchmark
                      ↓
          diagnostics / verification
```

The diagram is conceptual, not a requirement that every package import every lower package. Dependencies should remain narrower whenever possible.

### Forbidden core-direction dependencies after C2

```text
execution -> benchmark
execution -> evaluation
runtime   -> benchmark
runtime   -> evaluation
protocol  -> runtime
protocol  -> evaluation
protocol  -> benchmark
```

`benchmark` may orchestrate `execution` and consume `evaluation`; the inverse is not allowed.

Diagnostics and verification are terminal layers and may depend on canonical layers, but canonical layers must not depend on diagnostics or verification.

## Truth ownership rules

The machine-readable companion file `docs/architecture_truth_registry.json` is the registry of canonical truth ownership.

The governing rule is:

```text
one semantic truth -> one owner
one technical mechanism -> one implementation
```

Examples of semantic distinctions that must remain separate:

```text
ForecastWindow != ForecastRequest
ForecastCompleted != JobCommitted
MetricRecord != plain float
EvaluationEvidence != AcceptanceReport
BenchmarkSpec != ExperimentSpec
ForecastJob != ExecutionProvider
```

Examples of technical mechanisms that should not remain duplicated:

```text
canonical JSON encoding
SHA-256 fingerprint helpers
SHA-256 validation
safe path component validation
atomic file replacement
fsync directory handling
immutable file collision checking
verified immutable reads
```

## Legacy / compatibility classification

The following mechanisms remain useful but are not the canonical V0.13 runtime path.

### Compatibility API

```text
src/tsfm_lab/api.py
src/tsfm_lab/core/registry.py::forecast_zero_shot
ForecastRequest.legacy_target_matrix
```

Purpose: preserve the original `X[L,F] -> ForecastResult` adapter surface.

### Legacy/simple evaluation API

```text
src/tsfm_lab/evaluation/metrics.py
src/tsfm_lab/evaluation/split.py
```

Purpose: synthetic/simple functional diagnostics. Canonical evaluation truth is the V0.11 `EvaluationRequest -> MetricRecord -> EvaluationEvidence` path.

### Synthetic diagnostics

```text
src/tsfm_lab/benchmark/reference.py
scripts/run_fake_holdout.py
scripts/collect_results.py
scripts/validate_reference_results.py
results/fake_holdout_reference.json
results/summary_fake_holdout.md
```

Purpose: frozen synthetic diagnostic/reference artifacts. They are not V0.12 benchmark truth.

### Backend verification

```text
src/tsfm_lab/evidence/schema.py
scripts/check_backend_env.py
scripts/run_backend_smoke.py
scripts/validate_evidence.py
```

Purpose: real-package/checkpoint/environment verification. They are not V0.11 EvaluationEvidence or V0.12 ExperimentEvidence.

## Compression gates

### C0 — Baseline and truth registry

Deliverables:

- frozen V0.13 SHA recorded;
- canonical truth registry;
- target dependency rules;
- legacy/compatibility classification;
- explicit non-goals.

Gate:

```text
No Python behavior changed.
```

### C1 — Deduplicate pure mechanisms

Scope:

- canonical JSON encoding;
- stable SHA-256 helpers;
- digest validation;
- durable atomic write/read primitives shared by run/evaluation/benchmark stores.

Rules:

- no semantic object should lose validation;
- no persisted bytes or frozen fingerprints may change unintentionally;
- do not introduce a universal abstract store hierarchy;
- prefer small internal functions over framework-style abstractions.

Gate:

```text
same canonical bytes
same fingerprints
same state transitions
same tests
less mechanism duplication
```

### C2 — Repair dependency direction

Required moves:

```text
evaluation/artifacts.py forecast codec
    -> a core-level forecast artifact codec

execution/coordinator.py benchmark-plan helpers
    -> benchmark-side dispatch/orchestration
```

Gate:

```text
execution imports neither benchmark nor evaluation
```

### C3 — Demote legacy systems explicitly

Clarify/move synthetic diagnostic and backend verification modules so their names cannot be confused with canonical benchmark/evaluation truth.

Gate:

```text
A maintainer can tell from package/docs naming which paths are canonical and which are diagnostic/verification/compatibility.
```

### C4 — Reduce benchmark/evaluation public surface

Do not delete provenance or semantic invariants merely to reduce class count. Reduce the number of concepts a maintainer must learn from package exports and top-level docs.

Canonical first-level benchmark mental model:

```text
Benchmark
Experiment
Plan
Evidence
Acceptance / Comparison
```

Gate:

```text
Internal helper dataclasses may remain, but the public mental model is compact and layered.
```

### C5 — Rewrite project-facing architecture docs

Update README, developer guide, reviewer guide, docs index, runtime architecture, and package version/description where appropriate so they describe the real V0.13 architecture rather than the historical v0.7 wrapper.

Gate:

```text
Documentation and code describe the same system.
```

### C6 — Add one Golden Path

Add one compact architecture regression test that demonstrates:

```text
Tiny Dataset
 -> Task
 -> RollingOrigin Protocol
 -> ExperimentPlan
 -> ForecastJob
 -> InProcessProvider
 -> JobCommitted
 -> Evaluation
 -> ExperimentEvidence
 -> Acceptance
```

This is a learning/architecture test, not a replacement for focused invariant tests.

Gate:

```text
A reviewer can understand the system by reading one small end-to-end test plus the architecture document.
```

### C7 — Regression closure

Run the full suite and add explicit compatibility tests for any shared canonicalization/durability primitive introduced by the sprint.

Required invariants include:

- task/request/job/event/metric/evidence/plan identities remain deterministic;
- pre-existing frozen fixtures or expected digests remain byte-for-byte stable where the format is intentionally unchanged;
- crash/replay semantics remain unchanged;
- leakage boundaries remain unchanged;
- acceptance/comparability semantics remain unchanged;
- execution provider choice does not change semantic job identity.

### C8 — Compression freeze

Only after C0-C7 close:

- write a compression freeze note;
- record the final commit SHA;
- compare dependency graph and duplicate-mechanism inventory against this baseline;
- then begin V0.14 from that frozen SHA.

## Review rules for every compression commit

Every commit must be classifiable as exactly one of:

```text
MECHANISM DEDUP
DEPENDENCY REPAIR
LEGACY CLASSIFICATION
PUBLIC-SURFACE COMPRESSION
DOCUMENTATION REALIGNMENT
REGRESSION COVERAGE
```

A commit that changes forecasting/evaluation/benchmark semantics belongs outside this sprint unless it fixes a demonstrated bug and is reviewed separately.

For any moved or deduplicated identity mechanism, reviewers must ask:

1. Did canonical bytes change?
2. Did any SHA-256 identity change?
3. Did persistence ordering or fsync behavior change?
4. Did canonical truth ownership change?
5. Did an import edge reverse direction?

If a canonical identity changes, the change must be explicit, justified, and treated as a semantic migration rather than compression.

## C0 baseline conclusion

The frozen V0.13 architecture is not being replaced. The sprint preserves the semantic chain:

```text
Semantics
 -> Visibility
 -> Execution
 -> Evaluation
 -> Benchmark
```

and compresses the implementation around it.
