# General Forecasting Closure

Status: **G0/G1/G2 SOURCE-MATERIALIZED; VALIDATION PENDING**

This program exists to prove that the repository's canonical forecasting semantics are not an electricity-specific abstraction with generic names. The electricity day-ahead work remains the first deep domain frontend, while the forecasting core must survive representative non-domain-specific tasks, protocol implementations, and adapter capability checks.

The repository-wide rule remains:

> Claim <= committed source <= reproducible evidence <= validated closure.

Hosted GitHub Actions quota is currently exhausted, and the available execution container cannot reach GitHub to clone the branch. These stations therefore must not be described as closed until their tests execute in an available checkout/environment.

## Scope

The current source-materialized program addresses:

1. Can protocol runtime operate without a concrete `RollingOriginProtocol` type dependency?
2. Can benchmark case identity and expected-matrix construction accept a non-rolling protocol implementation?
3. Is there a model-independent request-plan seam between protocol/domain compilation and benchmark expansion?
4. Can the generic semantic core represent the Core-8 forecasting settings without electricity-specific concepts?
5. Can current adapter routes declare, preflight, and fail closed on the subset of `ForecastRequest` semantics they actually consume?

It deliberately does **not** add anomaly detection, classification, imputation, causal inference, reinforcement learning, continuous-time event modeling, or a universal time-series task abstraction.

## G0 — Core-8 semantic probes

`tests/test_general_forecasting_core.py` defines eight representative contract probes:

| Probe | Setting | Required semantic surface |
| --- | --- | --- |
| P1 | univariate point-only | empty quantile contract, fixed horizon |
| P2 | univariate probabilistic | requested quantile levels |
| P3 | multivariate target | stable multi-target feature identity |
| P4 | panel / multi-series | explicit `series_key` identity |
| P5 | observed past covariate | publication-lag masking |
| P6 | known-future covariate | horizon-aligned future-known payload |
| P7 | static feature | per-series static payload |
| P8 | rich mixed request | target + observed + known-future + static, with evaluation truth excluded from the request |

These probes test the semantic core through `DatasetSpec -> ForecastDataset -> ForecastTaskSpec -> ForecastWindow -> ForecastRequest`. They do not claim that every existing model adapter can consume every rich request.

That distinction is intentional:

`core representability != adapter capability`.

## G1 — protocol seam

### Before

The generic runtime and benchmark control plane named `RollingOriginProtocol` directly in their type contracts. That made rolling origin both an implementation and an architectural type truth.

### After

`protocol.contracts.ForecastOriginProtocol` is a structural contract requiring only:

- deterministic `identity_payload()`;
- deterministic `enumerate_origins(task, total_length=...)`.

`RollingOriginProtocol` now supplies its identity through that generic seam.

The generic runtime accepts `ForecastOriginProtocol`, not a rolling-specific class.

A synthetic `ExplicitOriginProtocol` in `tests/test_general_forecasting_protocol.py` proves the intended direction: a non-rolling protocol can materialize canonical requests and participate in benchmark expected-matrix construction without modifying `tasks/`, `ForecastRequest`, `ForecastResult`, runtime job identity, or evaluation contracts.

## ForecastRequestPlan

`protocol.plan.ForecastRequestPlan` is the pre-execution denominator seam.

Conceptually:

```text
Protocol / Domain Compiler
        |
        v
ForecastRequestPlan
        |
        v
Benchmark x Systems Under Test x Repetitions
```

The plan contains:

- canonical protocol provenance;
- the complete canonical `ForecastRequest` set;
- a protocol fingerprint independent of any model route.

`materialize_request_plan(dataset, task, protocol)` is the fixed-task generic constructor used by the current benchmark path.

`ForecastRequestPlan.from_requests(...)` intentionally also accepts already-compiled requests. This is the extension seam for future domain protocols whose request geometry cannot be expressed as one ordinary rolling-origin enumeration.

The container does not require all requests to share one task fingerprint. The current `BenchmarkCaseSpec` still binds one `ForecastTaskSpec`, so mixed-task request-plan benchmark admission is **not yet claimed**.

## G2 — Adapter Capability Closure

G2 introduces one canonical machine-checkable distinction:

```text
ForecastRequest can represent X
!=
current adapter route can consume X
```

`tsfm_lab.adapters.capabilities.AdapterCapabilities` now records the current route's support status for:

- multiple target columns;
- past covariates;
- known-future covariates;
- static features;
- history availability masks;
- joint multi-series input;
- point-only requests;
- quantile forecasts / fixed quantile grids;
- regular-frequency configuration requirements.

Support is tri-state:

- `supported`;
- `unsupported`;
- `unverified`.

`unverified` fails closed. It exists specifically so an upstream family capability or a plausible code path cannot be promoted into a harness claim without route evidence.

### Current-source audit result

Every currently registered route still inherits the legacy target-only `forecast_request()` projection. Therefore none of the current eight routes claims past covariates, future covariates, static features, or unavailable-history masks, even if a broader upstream model family may support them.

All current routes admit multiple target columns through `X[L,F]`, but this does **not** mean the same multivariate semantics:

- classical baselines: rule-independent per target;
- Chronos2 AutoGluon / TimesFM / Moirai2: shared-model feature-as-item independent series;
- Chronos2 Direct / Toto2: learned-joint target matrix.

Panel datasets remain supported at the protocol/core level by emitting one request per `series_key`; no current adapter claims joint multi-series/global input in one call.

### Preflight position

Execution now performs capability preflight after adapter construction but **before** `load()` / checkpoint work:

```text
instantiate route
-> validate ForecastRequest capabilities
-> load/cache backend
-> forecast_request
-> finalize ForecastResult
```

This prevents a semantically illegal request from importing/downloading/loading a heavyweight model before failing.

### Frequency closure

Chronos2 AutoGluon and Moirai2 currently obtain regular frequency from adapter constructor configuration (`freq`), not automatically from `ForecastRequest.frequency`.

G2 therefore requires:

1. adapter `freq` is explicitly configured;
2. configured frequency and request frequency are equivalent when both exist.

This closes a previously silent surface where a `15min` request could otherwise be executed using an hourly adapter configuration.

### Point-only closure

The current route evidence is intentionally asymmetric:

- baselines: supported;
- TimesFM: supported by current converter/source path;
- Moirai2: supported by current converter/source path;
- Chronos2 AutoGluon: unverified;
- Chronos2 Direct: unverified;
- Toto2: unsupported by the current converter implementation.

This status is encoded in tests rather than inferred from model-family documentation.

The reviewer-facing matrix is `docs/model_capability_matrix.md`.

## What remains intentionally open

### G3 — external bridge semantic closure

FEV and GIFT-Eval remain abstraction stress tests. Bridge failures should be classified into:

1. core representability gap;
2. protocol representability gap;
3. metric/reduction semantic mismatch;
4. incomplete bridge implementation;
5. ambiguous external semantics.

One known example is the current FEV point-only rejection: the core already has end-to-end point-only evidence, so the bridge's older statement that the core requires non-empty quantiles must be re-audited rather than accepted as architectural truth.

### G4 — request-plan-native benchmark cases

The current `BenchmarkCaseSpec` still owns one fixed task plus one origin protocol. A future station may allow benchmark cases to bind a precompiled `ForecastRequestPlan` directly. That is the natural seam for electricity market-day plans with per-origin physical horizon/task identity.

This should be implemented only after G0-G2 source changes are validated and after the A7 denominator requirements are checked against the request-plan seam.

## Non-goals

G0-G2 do not change:

- electricity A0-A6 closure evidence;
- A7 status (`OPEN`);
- durable execution semantics;
- evaluation evidence identity;
- external metric definitions;
- external model-family capability claims;
- default branch status.

## Closure gate

G0/G1 may be marked closed only after all of the following are true:

1. existing protocol/runtime/benchmark tests pass;
2. Core-8 probes pass;
3. non-rolling protocol benchmark tests pass;
4. existing FEV/GIFT bridge tests remain unchanged unless a separately justified semantic correction is made;
5. architecture dependency checks remain green;
6. no electricity-domain import appears in generic protocol code;
7. no existing rolling-origin benchmark identity changes for equivalent input semantics.

G2 additionally requires:

1. every registered adapter has exactly one audited capability profile;
2. current rich-request semantics fail before backend load for legacy routes;
3. custom request-aware adapters can declare richer capabilities explicitly;
4. fixed quantile-grid routes fail before backend load on unsupported levels;
5. Chronos2 AutoGluon / Moirai2 frequency configuration is preflighted against request semantics;
6. point-only `supported / unsupported / unverified` states have source/unit evidence matching the matrix;
7. existing adapter/session/runtime tests remain green.

Until those tests run successfully, the correct status is **source-materialized, validation pending**.
