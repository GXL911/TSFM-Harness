# timesfm3-seoul-formal-v1



Planned cells: **196**. Status counts: `{'evaluated': 196}`.

Required metric and execution completeness is checked per model run in report.json. This automatic completeness check is separate from project acceptance review.

## Scores

Micro pools sufficient statistics; macro averages window scores. Sources stay separate. Missing or undefined metrics keep their denominators.

| Source / case | Model | Windows | Point source | Metric | Micro | Window macro |
| --- | --- | --- | --- | --- | --- | --- |
| uci-seoul-bike / T | last | 28/28 | last_observation | mae | 422.623512 | 422.623512 |
| uci-seoul-bike / T | last | 28/28 | last_observation | rmse | 550.098759 | 502.045507 |
| uci-seoul-bike / T | daily | 28/28 | seasonal_lag_observation | mae | 152.660714 | 152.660714 |
| uci-seoul-bike / T | daily | 28/28 | seasonal_lag_observation | rmse | 308.609140 | 223.899229 |
| uci-seoul-bike / T | weekly | 28/28 | seasonal_lag_observation | mae | 255.343750 | 255.343750 |
| uci-seoul-bike / T | weekly | 28/28 | seasonal_lag_observation | rmse | 479.422239 | 327.528757 |
| uci-seoul-bike / T | timesfm3 | 28/28 | q0.5_median | mae | 112.800831 | 112.800831 |
| uci-seoul-bike / T | timesfm3 | 28/28 | q0.5_median | rmse | 205.874516 | 157.993474 |
| uci-seoul-bike / H | timesfm3 | 28/28 | q0.5_median | mae | 130.926823 | 130.926823 |
| uci-seoul-bike / H | timesfm3 | 28/28 | q0.5_median | rmse | 249.799807 | 182.220027 |
| uci-seoul-bike / F | timesfm3 | 28/28 | q0.5_median | mae | 133.712036 | 133.712036 |
| uci-seoul-bike / F | timesfm3 | 28/28 | q0.5_median | rmse | 254.441408 | 184.687166 |
| uci-seoul-bike / O | timesfm3 | 28/28 | q0.5_median | mae | 147.985424 | 147.985424 |
| uci-seoul-bike / O | timesfm3 | 28/28 | q0.5_median | rmse | 262.220570 | 200.452142 |

## Paired comparisons

Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.

| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |
| --- | --- | --- | --- | --- |
| future-given-same-history | mae | 28/28 | +2.785213 | 15 / 0 / 13 |
| future-given-same-history | rmse | 28/28 | +2.467139 | 14 / 0 / 14 |
| calendar-representation | mae | 28/28 | +14.273388 | 11 / 0 / 17 |
| calendar-representation | rmse | 28/28 | +15.764976 | 8 / 0 / 20 |
| history-calendar | mae | 28/28 | +18.125992 | 9 / 0 / 19 |
| history-calendar | rmse | 28/28 | +24.226553 | 10 / 0 / 18 |

## Execution costs

Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.

| Model | Cold calls / seconds | Warm calls | Warm median seconds |
| --- | --- | --- | --- |
| last | 1 / 0.016000 | 27 | 0.000000 |
| daily | 1 / 0.000000 | 27 | 0.000000 |
| weekly | 1 / 0.000000 | 27 | 0.000000 |
| timesfm3 | 1 / 6.328000 | 111 | 0.422000 |

## Error by prediction step and target

| Case | Model | Target | Steps | Windows | MAE | RMSE | Bias |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T | last | target | 1–6 | 28/28 | 439.809524 | 538.493589 | 438.690476 |
| T | last | target | 7–12 | 28/28 | 345.791667 | 468.916158 | 41.863095 |
| T | last | target | 13–18 | 28/28 | 407.101190 | 490.649600 | -184.517857 |
| T | last | target | 19–24 | 28/28 | 497.791667 | 678.114916 | -477.077381 |
| T | daily | target | 1–6 | 28/28 | 63.363095 | 97.292606 | -5.065476 |
| T | daily | target | 7–12 | 28/28 | 208.279762 | 398.013512 | -15.351190 |
| T | daily | target | 13–18 | 28/28 | 153.797619 | 301.112679 | -35.166667 |
| T | daily | target | 19–24 | 28/28 | 185.202381 | 349.869908 | -22.976190 |
| T | weekly | target | 1–6 | 28/28 | 99.386905 | 180.124015 | -83.648810 |
| T | weekly | target | 7–12 | 28/28 | 230.327381 | 425.070113 | -134.244048 |
| T | weekly | target | 13–18 | 28/28 | 316.380952 | 506.633414 | -118.250000 |
| T | weekly | target | 19–24 | 28/28 | 375.279762 | 670.504328 | -276.660714 |
| T | timesfm3 | target | 1–6 | 28/28 | 41.365887 | 57.453431 | -18.220276 |
| T | timesfm3 | target | 7–12 | 28/28 | 128.032068 | 253.483996 | -7.398124 |
| T | timesfm3 | target | 13–18 | 28/28 | 133.075794 | 216.778805 | 14.391841 |
| T | timesfm3 | target | 19–24 | 28/28 | 148.729576 | 234.497724 | -5.498806 |
| H | timesfm3 | target | 1–6 | 28/28 | 45.652842 | 62.642479 | -27.730733 |
| H | timesfm3 | target | 7–12 | 28/28 | 149.625209 | 277.612787 | -40.648946 |
| H | timesfm3 | target | 13–18 | 28/28 | 137.354310 | 243.960042 | -17.009894 |
| H | timesfm3 | target | 19–24 | 28/28 | 191.074929 | 330.288256 | -52.822747 |
| F | timesfm3 | target | 1–6 | 28/28 | 46.436903 | 63.281397 | -27.613284 |
| F | timesfm3 | target | 7–12 | 28/28 | 157.391467 | 292.283514 | -44.745316 |
| F | timesfm3 | target | 13–18 | 28/28 | 140.004738 | 249.832330 | -48.104358 |
| F | timesfm3 | target | 19–24 | 28/28 | 191.015036 | 327.278689 | -67.745190 |
| O | timesfm3 | target | 1–6 | 28/28 | 50.263267 | 70.052359 | -32.245382 |
| O | timesfm3 | target | 7–12 | 28/28 | 177.334581 | 295.156827 | -47.104487 |
| O | timesfm3 | target | 13–18 | 28/28 | 169.587121 | 282.315063 | -61.217429 |
| O | timesfm3 | target | 19–24 | 28/28 | 194.756727 | 321.421575 | -72.693655 |

## Failures

None.

## Scope and replay

Probabilistic availability and native forecast semantics are saved in report.json. A point-only forecast leaves quantile metrics explicitly not applicable; baseline quantiles may be synthetic.

Replay recomputes legal windows from retained source CSVs, verifies the frozen plan and durable events, and scores the committed predictions without loading a model. report.json contains record IDs, full paired results and metric status counts.

Scalar counts are not independent sample sizes. No significance claim is made; repeated inference is not an additional statistical sample.

- Pilot and formal dates were fixed together before inference; pilot's eight dates are included in formal's 28, never count them as independent extra samples.
- No performance gate, tuning or outcome-dependent selection; proceed to formal after checking execution correctness even if pilot changes are negative.
- Pretraining overlap unknown; no significance or broad generalization claim from four seasonal blocks.
- H/F share exact visible history; F/O changes representation as well as history and is not a pure future-information effect.
- Timezone is an explicit interpretation; future weather/operating-state observations are not admitted.
- Same 28 days and exact T/H/F/O cases as Chronos2 Seoul formal; this second-model plan is fixed before its ETT outcomes.
- This is not a new independent dataset population or a duplicate 56-cell pilot.
