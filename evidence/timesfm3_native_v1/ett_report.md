# timesfm3-ett-native-v1

Second native model, predeclared same-history future-calendar comparison

Planned cells: **16**. Status counts: `{'evaluated': 16}`.

Required metric and execution completeness is checked per model run in report.json. This automatic completeness check is separate from project acceptance review.

## Scores

Micro pools sufficient statistics; macro averages window scores. Sources stay separate. Missing or undefined metrics keep their denominators.

| Source / case | Model | Windows | Point source | Metric | Micro | Window macro |
| --- | --- | --- | --- | --- | --- | --- |
| ETTh1 / H | timesfm3 | 8/8 | q0.5_median | mae | 1.412205 | 1.412205 |
| ETTh1 / H | timesfm3 | 8/8 | q0.5_median | rmse | 1.854207 | 1.750249 |
| ETTh1 / F | timesfm3 | 8/8 | q0.5_median | mae | 1.418003 | 1.418003 |
| ETTh1 / F | timesfm3 | 8/8 | q0.5_median | rmse | 1.855882 | 1.754608 |

## Paired comparisons

Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.

| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |
| --- | --- | --- | --- | --- |
| future-given-same-history | mae | 8/8 | +0.005799 | 5 / 0 / 3 |
| future-given-same-history | rmse | 8/8 | +0.004359 | 5 / 0 / 3 |

## Execution costs

Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.

| Model | Cold calls / seconds | Warm calls | Warm median seconds |
| --- | --- | --- | --- |
| timesfm3 | 1 / 4.812000 | 15 | 0.781000 |

## Error by prediction step and target

| Case | Model | Target | Steps | Windows | MAE | RMSE | Bias |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H | timesfm3 | OT | 1–6 | 8/8 | 0.775259 | 1.104816 | -0.046327 |
| H | timesfm3 | OT | 7–12 | 8/8 | 1.838208 | 2.241584 | -0.191340 |
| H | timesfm3 | OT | 13–18 | 8/8 | 1.588249 | 1.961824 | 0.514792 |
| H | timesfm3 | OT | 19–24 | 8/8 | 1.447103 | 1.912657 | 0.162120 |
| F | timesfm3 | OT | 1–6 | 8/8 | 0.782365 | 1.106027 | -0.088266 |
| F | timesfm3 | OT | 7–12 | 8/8 | 1.824771 | 2.214081 | -0.247638 |
| F | timesfm3 | OT | 13–18 | 8/8 | 1.587315 | 1.945620 | 0.440689 |
| F | timesfm3 | OT | 19–24 | 8/8 | 1.477562 | 1.966291 | 0.072293 |

## Failures

None.

## Mechanism probes

These separate counterfactual jobs do not contribute to accuracy scores or their denominator.

- information-contract: passed; {'forecasted': 7}, planned 7 jobs. Full checks, failures and costs are in report.json.

## Scope and replay

Probabilistic availability and native forecast semantics are saved in report.json. A point-only forecast leaves quantile metrics explicitly not applicable; baseline quantiles may be synthetic.

Replay recomputes legal windows from retained source CSVs, verifies the frozen plan and durable events, and scores the committed predictions without loading a model. report.json contains record IDs, full paired results and metric status counts.

Scalar counts are not independent sample sizes. No significance claim is made; repeated inference is not an additional statistical sample.

- Eight fixed ETT windows, not an official benchmark split or independent population.
- ETT outcomes were inspected in past Chronos2 work; second-model outcomes were not used to choose this protocol.
- Pretraining overlap unknown; no significance or universal-mechanism claim.
- Mask means redaction before official NaN interpolation, not learned missingness treatment.
- Static features and joint multi-series requests are unsupported; promoted targets are one joint multivariate group.
