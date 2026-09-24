# General Forecasting Closure

Status: **G0/G1/G2 CLOSED; G3 SOURCE-MATERIALIZED, VALIDATION PENDING**

This program proves that the repository's canonical forecasting semantics are not an electricity-specific abstraction with generic names. The electricity day-ahead work remains the first deep domain frontend, while the forecasting core must survive representative generic tasks, alternative protocol implementations, adapter capability admission, and external benchmark translation.

The repository-wide rule is:

> Claim <= committed source <= reproducible evidence <= validated closure.

## Closed baseline: G0-G2

G0-G2 were validated in a clean local checkout of commit `2a562e57d37f42d169a15a754aaed811c9e8d298` after hosted GitHub Actions quota became unavailable.

Closure evidence:

```text
git status --short       -> clean
ruff check .             -> All checks passed!
git diff --check         -> clean
pytest full suite        -> 382 passed
reference validator      -> Synthetic diagnostic artifacts are valid.
electricity evidence     -> A5 valid; A6 valid
```

`validate_evidence.py` reports that no accepted real-backend verification manifests are committed. That is an independent backend-evidence limitation and does not upgrade or downgrade the semantic/architectural G0-G2 closure.

### G0 — Core-8 semantic representability

`tests/test_general_forecasting_core.py` probes eight representative settings:

| Probe | Setting | Required semantic surface |
| --- | --- | --- |
| P1 | univariate point-only | empty quantile contract, fixed horizon |
| P2 | univariate probabilistic | requested quantile levels |
| P3 | multivariate target | stable multi-target identity |
| P4 | panel / multi-series | explicit `series_key` identity |
| P5 | observed past covariate | publication-lag availability mask |
| P6 | known-future covariate | horizon-aligned future-known payload |
| P7 | static feature | per-series static payload |
| P8 | rich mixed request | target + observed + future-known + static without future-target leakage |

These probes establish **core representability**, not universal adapter support.

### G1 — Protocol and request-plan seam

`ForecastOriginProtocol` is structural rather than tied to `RollingOriginProtocol`. A synthetic non-rolling implementation can enumerate canonical origins and participate in benchmark planning without teaching generic runtime code domain-specific semantics.

`ForecastRequestPlan` is the model-independent denominator seam:

```text
Protocol / Domain Compiler
        ->
ForecastRequestPlan
        ->
Benchmark x Systems Under Test x Repetitions
```

The plan can also contain already-compiled canonical requests. This is the extension seam for domain protocols whose physical request geometry does not fit one ordinary rolling-origin task.

The current `BenchmarkCaseSpec` still owns one task plus one protocol. Direct mixed-task request-plan admission into benchmark cases remains open for G4 rather than being invented speculatively.

### G2 — Adapter capability admission

G2 makes one distinction machine-checkable:

```text
ForecastRequest can represent X
!=
current adapter route can consume X
```

`AdapterCapabilities` is tri-state:

- `supported`;
- `unsupported`;
- `unverified`.

`unverified` fails closed. Family documentation or a plausible upstream API is not sufficient to claim route support.

Execution order is:

```text
instantiate route
-> capability preflight
-> load/cache backend
-> forecast_request
-> ForecastResult
```

Therefore semantically illegal requests fail before heavyweight backend loading.

Current source audit also preserves these distinctions:

```text
multiple target columns != learned joint multivariate semantics
panel orchestration       != joint/global multi-series model input
capability support        != real package/checkpoint availability
```

Point-only support is route-specific rather than inferred from model family reputation.

During full-suite closure, regression testing also exposed and fixed a persistent-worker hard-timeout race: a warm worker that created its completion status after the deadline could previously skip the wait-loop deadline check. The provider now checks the deadline again before accepting the completed status artifact.

## G3 — External Benchmark Semantic Closure

G3 treats FEV and GIFT-Eval as abstraction stress tests. It does not attempt to make the canonical core imitate every external benchmark detail.

The analysis stack is:

```text
Core Representability
        ->
Protocol Representability
        ->
Adapter Capability
        ->
Metric Semantics
        ->
External Benchmark Bridge
```

Every audited semantic limitation is classified by its first proven root cause:

| Code | Kind |
| --- | --- |
| R1 | core representability gap |
| R2 | protocol representability gap |
| R3 | metric / reduction semantic mismatch |
| R4 | bridge implementation / data / control-plane debt |
| R5 | external ambiguity / underdetermined semantics |

The machine-readable registry is `src/tsfm_lab/bridges/semantic_audit.py`. Each entry contains a pinned external `repo@revision:path` evidence reference.

The reviewer-facing derivation is `docs/external_benchmark_semantic_closure.md`.

### G3 source-pinned findings

FEV is audited against `autogluon/fev@81cf1255bb0c88dc039ae9bca23f73db6d9dfa61`.

GIFT-Eval is audited against `SalesforceAIResearch/gift-eval@4d5ab3fa0fe7451bbf59bb1ff6dd76e6e414d64a`; that revision declares `gluonts~=0.15.1`, so metric semantics are checked against `awslabs/gluonts@v0.15.1`.

Current findings:

- FEV point-only rejection was stale bridge debt: **R4 RESOLVED**.
- FEV context-range / timestamp-offset / relative-cutoff geometry: **R2 OPEN**.
- FEV multivariate RMSE, MASE edge handling, and WQL reduction: **R3 OPEN**.
- FEV `generate_univariate_targets_from`: **R4 OPEN** because the transformed canonical result is representable but the definition-only bridge does not perform the dataset rewrite.
- FEV final arithmetic mean across evaluation-window scores: **R4 OPEN** because the aggregation layer can express macro aggregation but the bridged case does not bind that external aggregation requirement.
- GIFT point metrics distinguish forecast source (`mean` versus `q=0.5`): **R3 OPEN**.
- GIFT standard-grid WQL has an aligned global sufficient-statistics formula on positive request-level denominators, but request-local zero-denominator behavior differs: **R3 OPEN edge state**.
- GIFT multivariate target and past-dynamic arrays have deterministic positional axes, so the missing canonical-column materialization is **R4 OPEN**, not R5.
- A non-standard WQL quantile grid is representable mathematically but outside the currently audited official GIFT profile; the separate-profile translation is **R4 OPEN**.

No **R1 OPEN** core representability gap and no **R5 OPEN** external ambiguity have been proven in the currently audited FEV/GIFT surfaces. That is an audit result, not a claim that future external benchmarks cannot expose either class.

### FEV point-only correction

The old bridge rejected empty quantiles because it claimed `ForecastTaskSpec/ForecastRequest` required non-empty quantiles. G0 already disproved that claim, and current FEV source explicitly permits `quantile_levels=[]` for non-quantile metrics and constructs `q_pred` with `Q=0`.

G3 removes only that stale bridge restriction. It does not weaken metric-specific quantile requirements or adapter capability admission.

## What remains intentionally open

### G3 validation

The G3 source tree must still run in a clean checkout before being marked closed. Required gates are:

1. new external semantic taxonomy tests pass;
2. FEV point-only bridge tests pass;
3. existing FEV/GIFT bridge behavior remains fail-closed on R2/R3/R4 surfaces;
4. existing protocol/evaluation/adapter/execution/electricity tests remain green;
5. `ruff check .` is clean;
6. `git diff --check` is clean;
7. full repository pytest passes.

Until then, G3 remains **SOURCE-MATERIALIZED; VALIDATION PENDING**.

### G4 — Request-plan-native benchmark cases

`BenchmarkCaseSpec` still binds one fixed task plus one origin protocol. A future station may let benchmark cases bind a precompiled `ForecastRequestPlan` directly. That is the natural seam for electricity market-day plans with per-origin physical task/horizon identity.

G4 should be driven by concrete A7 denominator and market-day requirements rather than by speculative generalization.

## Non-goals

G0-G3 do not claim:

- universal time-series task support outside forecasting;
- every upstream model-family capability;
- real package/checkpoint verification for every adapter;
- semantic equivalence merely from equal metric names;
- full FEV compatibility;
- full GIFT-Eval leaderboard metric compatibility;
- that an external benchmark limitation must be repaired in the canonical core.

The desired architecture is not "support everything silently." It is:

```text
external definition
-> source-pinned semantic audit
-> exact translation where proven
-> explicit R1-R5 fail-closed boundary otherwise
```
