# seoul-bike-formal-v1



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
| uci-seoul-bike / T | chronos2 | 28/28 | q0.5_median | mae | 85.401966 | 85.401966 |
| uci-seoul-bike / T | chronos2 | 28/28 | q0.5_median | rmse | 164.272504 | 122.272692 |
| uci-seoul-bike / H | chronos2 | 28/28 | q0.5_median | mae | 101.228750 | 101.228750 |
| uci-seoul-bike / H | chronos2 | 28/28 | q0.5_median | rmse | 196.349295 | 141.653398 |
| uci-seoul-bike / F | chronos2 | 28/28 | q0.5_median | mae | 110.722996 | 110.722996 |
| uci-seoul-bike / F | chronos2 | 28/28 | q0.5_median | rmse | 228.689661 | 156.661897 |
| uci-seoul-bike / O | chronos2 | 28/28 | q0.5_median | mae | 103.329450 | 103.329450 |
| uci-seoul-bike / O | chronos2 | 28/28 | q0.5_median | rmse | 194.771833 | 142.443570 |

## Paired comparisons

Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.

| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |
| --- | --- | --- | --- | --- |
| future-given-same-history | mae | 28/28 | +9.494246 | 11 / 0 / 17 |
| future-given-same-history | rmse | 28/28 | +15.008499 | 10 / 0 / 18 |
| calendar-representation | mae | 28/28 | -7.393545 | 17 / 0 / 11 |
| calendar-representation | rmse | 28/28 | -14.218327 | 18 / 0 / 10 |
| history-calendar | mae | 28/28 | +15.826784 | 10 / 0 / 18 |
| history-calendar | rmse | 28/28 | +19.380705 | 10 / 0 / 18 |

## Execution costs

Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.

| Model | Cold calls / seconds | Warm calls | Warm median seconds |
| --- | --- | --- | --- |
| last | 1 / 0.015000 | 27 | 0.000000 |
| daily | 1 / 0.000000 | 27 | 0.000000 |
| weekly | 1 / 0.016000 | 27 | 0.000000 |
| chronos2 | 1 / 10.422000 | 111 | 0.218000 |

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
| T | chronos2 | target | 1–6 | 28/28 | 32.747287 | 50.341104 | -13.324209 |
| T | chronos2 | target | 7–12 | 28/28 | 82.248668 | 188.713038 | 3.322629 |
| T | chronos2 | target | 13–18 | 28/28 | 126.352872 | 208.471481 | 12.822846 |
| T | chronos2 | target | 19–24 | 28/28 | 100.259036 | 162.279469 | -21.037285 |
| H | chronos2 | target | 1–6 | 28/28 | 37.776111 | 56.852610 | -1.628962 |
| H | chronos2 | target | 7–12 | 28/28 | 103.604340 | 218.044746 | -12.426146 |
| H | chronos2 | target | 13–18 | 28/28 | 130.095900 | 224.204558 | -8.196556 |
| H | chronos2 | target | 19–24 | 28/28 | 133.438648 | 230.583537 | -79.221975 |
| F | chronos2 | target | 1–6 | 28/28 | 38.732979 | 58.347611 | -2.210435 |
| F | chronos2 | target | 7–12 | 28/28 | 108.071030 | 238.431574 | -24.051355 |
| F | chronos2 | target | 13–18 | 28/28 | 137.565595 | 250.317975 | -21.074316 |
| F | chronos2 | target | 19–24 | 28/28 | 158.522378 | 293.739164 | -105.422241 |
| O | chronos2 | target | 1–6 | 28/28 | 37.337110 | 57.013900 | -7.914183 |
| O | chronos2 | target | 7–12 | 28/28 | 108.359108 | 232.592080 | -24.555586 |
| O | chronos2 | target | 13–18 | 28/28 | 139.530911 | 236.874673 | -22.183604 |
| O | chronos2 | target | 19–24 | 28/28 | 128.090671 | 195.665521 | -72.312746 |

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
