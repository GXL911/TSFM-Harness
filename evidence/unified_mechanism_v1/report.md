# ett-mechanism-migration-v1

Bounded real-checkpoint validation of the unified mechanism workflow; not an accuracy-benefit study or official benchmark.

Planned cells: **1**. Status counts: `{'evaluated': 1}`.

Required metric and execution completeness is checked per model run in report.json. This automatic completeness check is separate from project acceptance review.

## Scores

Micro pools sufficient statistics; macro averages window scores. Sources stay separate. Missing or undefined metrics keep their denominators.

| Source / case | Model | Windows | Point source | Metric | Micro | Window macro |
| --- | --- | --- | --- | --- | --- | --- |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 1/1 | q0.5_median | mae | 0.935327 | 0.935327 |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 1/1 | q0.5_median | rmse | 1.092386 | 1.092386 |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 1/1 | q0.5_median | mean_pinball_loss | 0.286487 | 0.286487 |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 1/1 | q0.5_median | mean_weighted_quantile_loss | 0.058282 | 0.058282 |

## Paired comparisons

Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.

| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |
| --- | --- | --- | --- | --- |

## Execution costs

Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.

| Model | Cold calls / seconds | Warm calls | Warm median seconds |
| --- | --- | --- | --- |
| chronos2 | 1 / 3.260373 | 0 | N/A |

## Error by prediction step and target

| Case | Model | Target | Steps | Windows | MAE | RMSE | Bias |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ETTh1.cyclic_future | chronos2 | OT | 1–6 | 1/1 | 1.042782 | 1.208952 | 0.559467 |
| ETTh1.cyclic_future | chronos2 | OT | 7–12 | 1/1 | 1.292514 | 1.327692 | -1.292514 |
| ETTh1.cyclic_future | chronos2 | OT | 13–18 | 1/1 | 0.939543 | 1.138556 | 0.734255 |
| ETTh1.cyclic_future | chronos2 | OT | 19–24 | 1/1 | 0.466468 | 0.502582 | -0.182395 |

## Failures

None.

## Mechanism probes

These separate counterfactual jobs do not contribute to accuracy scores or their denominator.

- information-contract: passed; {'forecasted': 7}, planned 7 jobs. Full checks, failures and costs are in report.json.

## Scope and replay

Probabilistic availability and native forecast semantics are saved in report.json. A point-only forecast leaves quantile metrics explicitly not applicable; baseline quantiles may be synthetic.

Replay recomputes legal windows from retained source CSVs, verifies the frozen plan and durable events, and scores the committed predictions without loading a model. report.json contains record IDs, full paired results and metric status counts.

Scalar counts are not independent sample sizes. No significance claim is made; repeated inference is not an additional statistical sample.

- One fixed ETTh1 window validates migration and replay, not cross-domain generalization or accuracy gain.
- Counterfactual futures and promoted targets are mechanism jobs with no evaluation truth or accuracy scoring.
- Static features and joint multi-series inference remain outside this suite.
