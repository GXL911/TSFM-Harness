# General Forecasting Closure

Status: **G0/G1 SOURCE-MATERIALIZED; VALIDATION PENDING**

This station exists to prove that the repository's canonical forecasting semantics are not an electricity-specific abstraction with generic names. The electricity day-ahead work remains the first deep domain frontend, while the forecasting core must survive representative non-domain-specific tasks and protocol implementations.

The repository-wide rule remains:

> Claim <= committed source <= reproducible evidence <= validated closure.

Because hosted GitHub Actions quota is currently exhausted, this branch must not be described as closed until the tests are executed in an available environment.

## Scope

This station addresses four concrete generality questions:

1. Can protocol runtime operate without a concrete `RollingOriginProtocol` type dependency?
2. Can benchmark case identity and expected-matrix construction accept a non-rolling protocol implementation?
3. Is there a model-independent request-plan seam between protocol/domain compilation and benchmark expansion?
4. Can the generic semantic core represent the Core-8 forecasting settings without electricity-specific concepts?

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

`protocol.plan.ForecastRequestPlan` is the new pre-execution denominator seam.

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

The container does not require all requests to share one task fingerprint. The current `BenchmarkCaseSpec` still binds one `ForecastTaskSpec`, so mixed-task request-plan benchmark admission is **not yet claimed**. This distinction is deliberate and leaves the next change local instead of prematurely widening `ForecastTaskSpec`.

## Benchmark compatibility

`BenchmarkCaseSpec.protocol` now accepts the generic structural protocol seam. Benchmark identity uses generic `forecast_protocol_payload()` / `forecast_protocol_fingerprint()`.

The old helpers:

- `rolling_origin_protocol_payload()`;
- `rolling_origin_protocol_fingerprint()`;

remain as compatibility wrappers for callers that explicitly depend on the frozen rolling-origin naming.

Expected experiment cells are now built through `materialize_request_plan(...)` rather than calling rolling-origin request iteration directly.

## What remains intentionally open

### G2 — AdapterCapabilities

The core can represent rich requests, but the repository does not yet expose one canonical machine-checkable capability contract for adapters. The next station should distinguish capabilities such as:

- past covariates;
- known-future covariates;
- static features;
- history availability masks;
- multi-target forecasting;
- panel/global input;
- point-only output;
- quantile output.

Compatibility must be checked before backend execution, without weakening the existing fail-closed legacy projection.

### G3 — external bridge semantic closure

FEV and GIFT-Eval already act as useful abstraction stress tests. Bridge failures should be classified into:

1. core representability gap;
2. protocol representability gap;
3. metric/reduction semantic mismatch;
4. incomplete bridge implementation;
5. ambiguous external semantics.

One known example is the current FEV point-only rejection: the repository already has an end-to-end point-only contract test, so the bridge's older statement that the core requires non-empty quantiles must be re-audited rather than accepted as architectural truth.

### G4 — request-plan-native benchmark cases

The current `BenchmarkCaseSpec` still owns one fixed task plus one origin protocol. A future station may allow benchmark cases to bind a precompiled `ForecastRequestPlan` directly. That is the natural seam for electricity market-day plans with per-origin physical horizon/task identity.

This should be implemented only after the current G0/G1 source changes are validated and after the A7 denominator requirements are rechecked against the new seam.

## Non-goals

This station does not change:

- electricity A0-A6 closure evidence;
- A7 status (`OPEN`);
- durable execution semantics;
- evaluation evidence identity;
- external metric definitions;
- adapter backend behavior;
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

Until then, the correct status is **source-materialized, validation pending**.
