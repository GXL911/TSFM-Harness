# External Benchmark Semantic Closure

Status: **G3 SOURCE-MATERIALIZED; VALIDATION PENDING**

G3 audits external benchmark translation at the level of executable semantics rather than benchmark names. The governing rule is:

> Similar names are not semantic equivalence. A bridge claim requires source-pinned agreement on task geometry, information availability, forecast artifact requirements, metric formula, reduction order, and edge-case handling.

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

A bridge rejection is classified by its first proven root cause:

| Code | Kind | Meaning |
| --- | --- | --- |
| R1 | core representability gap | canonical task/request/result/evaluation objects cannot express the external semantic object |
| R2 | protocol representability gap | the core can express the information, but current protocol geometry cannot compile the external origin/context rule exactly |
| R3 | metric / reduction semantic mismatch | formulas, forecast source, reduction order, or edge-state handling differ |
| R4 | bridge implementation debt | the repository has enough semantic primitives, but bridge/data/control-plane translation does not yet wire them through |
| R5 | external ambiguity | external source does not determine enough semantics to construct a canonical object without an arbitrary choice |

The machine-readable registry is `tsfm_lab.bridges.semantic_audit.EXTERNAL_BRIDGE_SEMANTIC_AUDIT`.
Every audit record carries a pinned `repo@revision:path` evidence reference.

## Source pins

G3 conclusions are tied to these source revisions:

- FEV: `autogluon/fev@81cf1255bb0c88dc039ae9bca23f73db6d9dfa61`.
- GIFT-Eval: `SalesforceAIResearch/gift-eval@4d5ab3fa0fe7451bbf59bb1ff6dd76e6e414d64a`.
- GIFT-Eval declares `gluonts~=0.15.1`; metric semantics are audited against `awslabs/gluonts@v0.15.1` rather than a moving GluonTS main branch.

Upgrading any source pin requires re-auditing affected registry entries before preserving an `exact` bridge claim.

## FEV audit

### Point-only: R4 resolved

The old bridge rejected `quantile_levels=[]` with the claim that `ForecastTaskSpec/ForecastRequest` required non-empty quantiles. That was stale.

Current FEV source defines `quantile_levels` with default `[]`. In `_prepare_arrays`, `Q=0` materializes an empty `q_pred` with shape `[N,H,D,0]`. FEV only requires quantiles when the selected metric itself declares `needs_quantiles`.

The harness already has end-to-end point-only task/request/result/evaluation evidence. G3 therefore removes the bridge-only rejection:

```text
FEV point-only task
-> quantiles=()
-> ForecastTaskSpec
-> ForecastRequest
-> point ForecastResult
```

This is an R4 correction, not a new core feature.

### FEV single-window reduction

FEV builds:

```text
y_true : [N,H,D]
y_pred : [N,H,D]
q_pred : [N,H,D,Q]
```

Metric kernels receive `reduce_axes=(0,1)`: item and horizon axes are reduced first while target dimension `D` is retained. `EvaluationWindow.compute_metrics()` then averages the resulting per-target scores across `D`.

That ordering is semantically important.

### MAE

For one window, FEV computes each target dimension's mean absolute error over `N x H`, then averages target dimensions. Because every target dimension has the same cardinality, this equals a global mean absolute error over all `N x H x D` cells when all cells are present.

The internal MAE kernel therefore has compatible cell-level reduction semantics. Exact task-level reproduction still requires the FEV window aggregation rule below.

### RMSE

For target dimension `d`, FEV computes:

```text
RMSE_d = sqrt(mean_{N,H}(e^2))
FEV_RMSE = mean_d(RMSE_d)
```

The canonical internal RMSE stores additive squared-error sufficient statistics and applies one root after the global mean:

```text
Internal_RMSE = sqrt(mean_{H,F}(e^2))
```

For `D=1`, the metric kernel is compatible once series are aggregated with the correct sufficient statistics. For `D>1`, in general:

```text
mean_d(sqrt(MSE_d)) != sqrt(mean_d(MSE_d))
```

Therefore multivariate FEV RMSE remains **R3 OPEN**. The bridge correctly fails closed rather than mapping the metric by name.

### MASE

FEV computes a seasonal scale per item and target dimension. Undefined scale states can become non-finite and are excluded by FEV's safe-mean behavior.

The internal evaluator instead treats invalid request-level scale construction as explicit `MetricStatus.NOT_APPLICABLE`, with no numeric sufficient statistics. The aggregation layer refuses to silently aggregate non-computed records.

These are different evidence semantics, so FEV MASE remains **R3 OPEN**.

### WQL

FEV WQL reduces quantile loss and absolute target magnitude over item/horizon axes separately for each target dimension, forms a ratio per target dimension and quantile, averages quantiles, and finally averages target dimensions.

The internal `mean_weighted_quantile_loss` owns global additive statistics:

```text
numerator  = 2 * sum(pinball_loss)
normalizer = Q * sum(abs(target))
value      = numerator / normalizer
```

and returns `NOT_APPLICABLE` when the request-level absolute-target denominator is non-positive.

Consequences:

1. equal-weight averaging of per-target ratios is not generally one global ratio;
2. denominator edge-state handling differs;
3. a similarly named WQL is not sufficient evidence of equivalence.

FEV WQL remains **R3 OPEN**.

### Cross-window reduction: R4 open

FEV `Task.evaluation_summary()` computes each evaluation window's score independently and then arithmetic-means the window scores:

```text
window_1_score
window_2_score
...
window_K_score
        -> arithmetic mean
```

The harness evaluation layer can already express macro aggregation through `AggregationMode.MACRO`, so this is not R1 or R3 by itself. However, `BenchmarkCaseSpec` / `BridgedBenchmarkCase` currently does not bind that external aggregation requirement into the translated case.

Therefore `fev:window_macro_aggregation` is **R4 OPEN**. Translating the task and metric kernel alone is not sufficient to claim reproduction of the complete FEV `evaluation_summary` estimand.

### Other FEV surfaces

| Surface | Class | Status | Reason |
| --- | --- | --- | --- |
| `generate_univariate_targets_from` | R4 | OPEN | FEV performs a dataset identity rewrite; the transformed result is representable but the definition-only bridge does not materialize it |
| min/max context range | R2 | OPEN | FEV filtering/truncation range is richer than one fixed or unbounded context length |
| timestamp cutoff / offset-string window step | R2 | OPEN | current generic rolling protocol is index-based |
| non-default negative relative cutoff | R2 | OPEN | FEV defines it relative to each series end; current protocol stores absolute origin indices |
| unproven metric names / parameters | R3 | OPEN | name equality does not prove formula/reduction/edge semantics |

## GIFT-Eval audit

### Evaluation authority

At the pinned GIFT-Eval revision, the project declares `gluonts~=0.15.1`. Its documented evaluation call uses GluonTS `evaluate_model` with:

```text
axis=None
mask_invalid_label=True
allow_nan_forecast=False
seasonality=season_length
```

G3 therefore treats GluonTS v0.15.1 metric definitions plus GIFT-Eval's invocation parameters as the external semantic authority.

### GIFT array dimensions: R4, not R5

A deeper source audit changes the initial classification of multivariate target and past-dynamic dimensions.

GIFT-Eval's `Dataset` reads multivariate targets and past dynamic features as ordered array axes and derives `target_dim` / `past_feat_dynamic_real_dim` from their shapes. That means the external data does provide deterministic positional identity even when it does not provide semantic column names.

The bridge could therefore materialize a lossless canonical representation such as deterministic positional target/feature columns. The current definition-only bridge simply does not perform that representation rewrite and instead requires explicit names.

So these are **R4 OPEN** bridge/data-materialization gaps, not R5 external ambiguity.

This distinction matters: R5 means the external source itself does not determine the semantics; here it does determine the ordered coordinates.

### Standard WQL main reduction

GluonTS `MeanWeightedSumQuantileLoss` creates a `WeightedSumQuantileLoss` for each requested quantile:

```text
weighted_q_loss(q)
    = sum_quantile_loss(q) / sum_absolute_label
```

and averages those ratios over quantile levels. GluonTS quantile loss includes the conventional factor of 2.

With GIFT-Eval's `axis=None`, and when every internal request contributing to the aggregate has a positive absolute-target denominator, the internal additive statistics reproduce the same global formula:

```text
2 * sum(pinball) / (Q * sum(abs(target)))
```

This is why the current GIFT bridge retains a narrow standard-grid WQL profile instead of rejecting WQL merely by name.

### WQL denominator edge: R3 open

The equivalence above has a real boundary.

GIFT-Eval/GluonTS aggregates globally with `axis=None`. A series/window whose local target horizon sums to zero can still contribute quantile loss to a globally valid denominator supplied by other observations.

The internal metric is created per `ForecastRequest`. If that request's absolute-target sum is zero, the record becomes `NOT_APPLICABLE` before cross-request aggregation.

Therefore the finite positive-local-denominator path is aligned, but request-local zero-denominator semantics are not. This is **R3 OPEN** rather than being hidden behind the phrase "exact WQL".

### Point forecast source: R3 open

GIFT-Eval's GluonTS metrics bind an explicit forecast source:

- MAE / MAPE / sMAPE / MASE / ND default to quantile `0.5`;
- MSE / RMSE / NRMSE default to forecast type `mean`.

The current canonical point metrics consume `ForecastResult.point`. They do not carry an external metric parameter saying "use backend mean" versus "use q=0.5".

Therefore the full GIFT leaderboard point metric set is not mapped simply by matching metric names. The source-selection distinction remains **R3 OPEN**.

### Remaining GIFT-Eval surfaces

| Surface | Class | Status | Reason |
| --- | --- | --- | --- |
| multivariate array-axis materialization | R4 | OPEN | ordered dimensions are externally determined, but current bridge does not materialize positional canonical columns |
| past-dynamic array-axis materialization | R4 | OPEN | same representation issue for dynamic feature axes |
| full leaderboard metric family | R3 | OPEN | MSE, MAPE, sMAPE, MSIS, NRMSE, ND and forecast-source semantics are not all represented exactly |
| non-standard WQL profile | R4 | OPEN | the formula is representable, but current bridge intentionally binds the audited official 0.1..0.9 profile; variants require separate profile identity |

No audited GIFT surface currently requires an R5 classification after the array-axis source audit.

## Current architectural result

The important result of G3 is not "support every external benchmark". It is that unsupported semantics now have a falsifiable location.

For the currently audited FEV/GIFT set:

```text
R1 open core gaps:              0 proven
R2 protocol gaps:               present
R3 metric/reduction gaps:       present
R4 bridge/control/data debt:    present
R5 external ambiguity:          0 proven
```

The absence of a proven R1 or R5 is itself an audit result, not a guarantee that future external benchmarks cannot expose either class.

This is materially different from a generic `unsupported` flag: it says where new work belongs and prevents external benchmark quirks from contaminating the canonical forecasting core.

## Closure gate

G3 may be marked CLOSED when all of the following are true:

1. FEV point-only tasks no longer fail because of the stale non-empty-quantile claim;
2. every audited limitation has exactly one R1-R5 classification and at least one pinned source reference;
3. FEV multivariate RMSE, MASE, and WQL continue to fail closed until exact semantics are represented;
4. FEV timestamp/relative/context geometry remains classified as protocol semantics rather than approximated silently;
5. FEV cross-window macro reduction is explicitly recorded as unbound bridge/control-plane debt;
6. GIFT point-metric forecast-source semantics remain distinct from generic `ForecastResult.point`;
7. GIFT WQL's positive-denominator equivalence and zero-local-denominator mismatch are both recorded;
8. GIFT array-dimension omissions are classified as bridge materialization debt rather than external ambiguity;
9. existing bridge, protocol, evaluation, adapter, execution, and electricity tests remain green;
10. `ruff check .` and `git diff --check` are clean;
11. the full repository test suite passes in a clean checkout of the committed G3 tree.

Until those gates are executed, the correct state is **G3 SOURCE-MATERIALIZED; VALIDATION PENDING**.
