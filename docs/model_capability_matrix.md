# Model / Adapter Capability Matrix

This document describes the **current registered adapter routes in this repository**.
It does not infer capabilities from papers, model cards, family reputation, or
other upstream APIs.

The central distinction is:

> `core representability != adapter capability`

`ForecastRequest` can represent past covariates, known-future covariates,
static features, history-availability masks, multiple targets, and per-series
identity. None of that implies that a current adapter route consumes those
fields.

Machine-readable truth lives in `tsfm_lab.adapters.capabilities`.
Route-to-profile selection, adapter classes, packages and verifiers are registered
once in `tsfm_lab.adapters.routes`; see [model extension](model_extension.md).
This document is the reviewer-facing projection of the capability contract.

## Support states

| State | Meaning |
|---|---|
| `supported` | Current source route admits the request shape/semantic contract. |
| `unsupported` | Current route is known not to consume that semantic safely. |
| `unverified` | Source path may be plausible, but repository evidence is insufficient; preflight fails closed. |

`unverified` is deliberately different from `unsupported`. It prevents a
plausible upstream capability from being silently promoted into a harness claim.

## Current registered routes

| Route | Request path | Multi-target | Cross-target semantics | Past covariates | Future covariates | Static | Availability mask | Joint multi-series input | Point-only | Quantiles | Frequency requirement |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `last_value` | legacy `X[L,F]` projection | supported | rule-independent | unsupported | unsupported | unsupported | unsupported | unsupported | supported | empirical residual; arbitrary requested levels | not used |
| `seasonal_naive` | legacy `X[L,F]` projection | supported | rule-independent | unsupported | unsupported | unsupported | unsupported | unsupported | supported | empirical residual; arbitrary requested levels | not used |
| `moving_average` | legacy `X[L,F]` projection | supported | rule-independent | unsupported | unsupported | unsupported | unsupported | unsupported | supported | empirical residual; arbitrary requested levels | not used |
| `chronos2` | legacy `X[L,F]` projection | supported | shared model, feature-as-item independent series | unsupported | unsupported | unsupported | unsupported | unsupported | **unverified** | native quantile request is passed through | adapter `freq` configuration required |
| `chronos2_direct` | native named target/covariate group | supported | learned-joint within one request group | supported, numeric | supported, numeric | unsupported | supported, unavailable cells redacted to NaN | unsupported | supported, real checkpoint probe | requested levels within checkpoint range | not used |
| `timesfm` | legacy `X[L,F]` projection | supported | shared model, feature-as-item independent series | unsupported | unsupported | unsupported | unsupported | unsupported | supported by current source path | native fixed grid `0.1..0.9` | not used |
| `moirai2` | legacy `X[L,F]` projection | supported | shared model, feature-as-item independent series | unsupported | unsupported | unsupported | unsupported | unsupported | supported by current source path | quantiles extracted from forecast object/samples | adapter `freq` configuration required |
| `toto2` | legacy `X[L,F]` projection | supported | learned-joint over the target matrix | unsupported | unsupported | unsupported | unsupported | unsupported | **unsupported in current route** | native fixed grid `0.1..0.9` | not used |

## One native route and seven legacy routes

Seven registered routes currently inherit
`BaseZeroShotForecaster.forecast_request()`. The default implementation first
requires adapter compatibility and then projects the request through
`ForecastRequest.legacy_target_matrix()`.

That projection is intentionally legal only when:

- there are no past covariates;
- there are no future covariates;
- there are no static features;
- every history cell is available;
- history columns equal target columns;
- visible target history is finite.

`chronos2_direct` overrides this projection with a native dictionary group.
Named past covariates and the history of known-future variables enter
`past_covariates`; only legal future-known values enter `future_covariates`.
Numeric/visibility validation runs before checkpoint loading. Static features
and joint multi-series input remain unsupported.

The [bounded real-checkpoint ETTh1 study](chronos2_native_closure.md) exercises
this route with stored requests, predictions, scores, and mechanism probes.
An upstream family capability still does not imply that the other registered
routes consume it.

## Multi-target is not the same as multivariate modeling

All current routes admit more than one target column, but their cross-target
semantics and request paths differ:

- baselines operate independently by rule;
- `chronos2`, `timesfm`, and `moirai2` turn target columns into independent
  series/items under a shared model;
- `chronos2_direct` preserves named targets and covariates as one native
  learned-joint group; its legacy matrix API remains available;
- `toto2` preserves the target matrix as one learned-joint multivariate input.

The machine-readable `ForecastResult.semantics.cross_feature_semantics` remains
the owner of this distinction. `AdapterCapabilities.multiple_targets` only says
whether more than one target column is admitted.

## Panel / multi-series semantics

The generic forecasting core supports panel datasets through
`DatasetSpec.series_id_columns` and emits one canonical `ForecastRequest` per
series key.

That is different from a model consuming multiple series jointly in one call.
The current adapter routes are therefore characterized as:

```text
panel benchmark orchestration: supported by protocol/core
joint multi-series adapter input: unsupported by every current registered route
```

A future global-model route must declare and prove `joint_multi_series`
separately rather than reusing the word "panel" ambiguously.

## Availability masks

`ForecastRequest.history_available` can represent publication lags and other
legally unavailable historical cells. The current legacy adapter path cannot
consume that mask: `legacy_target_matrix()` requires every history cell to be
available and finite.

The seven legacy routes fail closed for mask-bearing requests.
`chronos2_direct` redacts unavailable cells to backend-native `NaN`, including
cells containing finite hidden values. A real checkpoint probe verifies that
hidden NaN and hidden `1e9` produce identical input digests and predictions.
This is a visibility policy, not an imputation claim.

## Point-only requests

Point-only is route-specific:

- the classical baselines support empty requested quantiles;
- the current TimesFM source path still obtains backend point predictions and
  can return an empty canonical quantile block;
- the current Moirai2 converter can construct the point from q0.5/mean/samples
  while returning an empty canonical quantile block;
- Chronos2 Direct supports point-only; a real pinned-checkpoint probe returns
  canonical quantiles with shape `(0,H,F)` and the native q0.5 median point;
- Chronos2 AutoGluon remains `unverified` for empty requested quantiles;
- Toto2 is marked `unsupported` because the current converter stacks requested
  quantile blocks and the empty-list path is not implemented.

This is exactly why `supported / unsupported / unverified` is preferable to a
binary family-level capability table.

## Quantile grids

Current preflight treats quantile restrictions as route semantics:

- TimesFM accepts only the quantiles exposed by its fixed source grid currently
  represented as `0.1, ..., 0.9`;
- Toto2 is bound to the same nine knot values and validates the checkpoint knot
  order before inference;
- baseline empirical quantiles are computed at requested levels;
- Chronos2 AutoGluon passes requested levels to its backend API;
- Chronos2 Direct passes requested levels but rejects levels outside the
  checkpoint range rather than allowing upstream clipping;
- Moirai2 extracts requested levels from the returned forecast representation.

A request outside a fixed route grid should fail before model loading rather
than fail after expensive inference or silently map to a nearby channel.

## Frequency is adapter-route configuration today

`ForecastRequest.frequency` is part of generic task/request semantics, but the
current Chronos2 AutoGluon and Moirai2 routes obtain frequency from adapter
constructor configuration (`freq`). They do not yet auto-wire the request field
into the backend.

G2 therefore preflights both conditions:

1. adapter `freq` must be configured for those routes;
2. if the request also carries a frequency, the two must be pandas-offset
   equivalent.

This prevents a request declared as `15min` from being silently executed under
an adapter configured as hourly.

## What `AdapterCapabilities` does not own

The capability contract intentionally does not absorb every backend constraint.
Examples that remain local to adapters include:

- minimum context length for baseline windows;
- Toto2 patch alignment and currently verified dtype policy;
- backend package/checkpoint availability;
- device compatibility;
- model loading completeness.

Those are runtime/configuration constraints, not request-semantic capabilities.

## Evidence boundary

The original G2 audit is source- and unit-contract-oriented. A passing converter/unit
test proves code-path semantics; it does **not** prove that a current external
package/checkpoint imports and performs real inference.

Real package/checkpoint evidence remains governed by
`docs/REAL_BACKEND_VERIFICATION.md`. The native Direct route now also has a
[real CPU evidence candidate](../evidence/candidates/chronos2_native_etth1_cpu.json)
and a [full replayable archive](../evidence/native_chronos2_etth1/). This verifies
one pinned numeric-covariate path and seven bounded mechanism probes; it does
not promote other routes, GPU support, full benchmark parity, or all checkpoint
versions. `evidence/accepted/` retains its reviewed-evidence boundary.

## Broader family capabilities are deliberately out of scope

Chronos-2, TimesFM, Moirai2, and Toto2 may expose broader workflows upstream.
Those family capabilities are not current TSFM-Harness capabilities until a
specific route:

1. consumes the corresponding canonical `ForecastRequest` semantics;
2. declares a machine-readable capability profile;
3. passes route-level tests;
4. produces real-backend evidence when the claim depends on the external
   package/checkpoint.
