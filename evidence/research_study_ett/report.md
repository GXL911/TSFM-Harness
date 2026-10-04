# ett-information-encoding-v1

Fixed-checkpoint replication and calendar-encoding pilot using the general CSV study entry. This is not an official ETT, FEV or GIFT benchmark.

Planned cells: **144**. Status counts: `{'evaluated': 144}`.

Required metric and execution completeness is checked per model run in report.json. This automatic completeness check is separate from project acceptance review.

## Scores

Micro pools sufficient statistics; macro averages window scores. Sources stay separate. Missing or undefined metrics keep their denominators.

| Source / case | Model | Windows | Point source | Metric | Micro | Window macro |
| --- | --- | --- | --- | --- | --- | --- |
| ETTh1 / ETTh1.target_only | chronos2 | 8/8 | q0.5_median | mae | 1.266476 | 1.266476 |
| ETTh1 / ETTh1.target_only | chronos2 | 8/8 | q0.5_median | rmse | 1.691793 | 1.586612 |
| ETTh1 / ETTh1.target_only | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.453224 | 0.453224 |
| ETTh1 / ETTh1.target_only | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.170433 | 0.267361 |
| ETTh1 / ETTh1.past_measurements | chronos2 | 8/8 | q0.5_median | mae | 1.264155 | 1.264155 |
| ETTh1 / ETTh1.past_measurements | chronos2 | 8/8 | q0.5_median | rmse | 1.650216 | 1.554532 |
| ETTh1 / ETTh1.past_measurements | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.425655 | 0.425655 |
| ETTh1 / ETTh1.past_measurements | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.160066 | 0.247424 |
| ETTh1 / ETTh1.cyclic_history | chronos2 | 8/8 | q0.5_median | mae | 1.320810 | 1.320810 |
| ETTh1 / ETTh1.cyclic_history | chronos2 | 8/8 | q0.5_median | rmse | 1.709174 | 1.622196 |
| ETTh1 / ETTh1.cyclic_history | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.465985 | 0.465985 |
| ETTh1 / ETTh1.cyclic_history | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.175232 | 0.275716 |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 8/8 | q0.5_median | mae | 1.388521 | 1.388521 |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 8/8 | q0.5_median | rmse | 1.816132 | 1.685135 |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.500586 | 0.500586 |
| ETTh1 / ETTh1.cyclic_future | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.188243 | 0.326137 |
| ETTh1 / ETTh1.onehot_history | chronos2 | 8/8 | q0.5_median | mae | 1.252455 | 1.252455 |
| ETTh1 / ETTh1.onehot_history | chronos2 | 8/8 | q0.5_median | rmse | 1.645512 | 1.552824 |
| ETTh1 / ETTh1.onehot_history | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.448202 | 0.448202 |
| ETTh1 / ETTh1.onehot_history | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.168545 | 0.263137 |
| ETTh1 / ETTh1.onehot_future | chronos2 | 8/8 | q0.5_median | mae | 1.252834 | 1.252834 |
| ETTh1 / ETTh1.onehot_future | chronos2 | 8/8 | q0.5_median | rmse | 1.637055 | 1.562146 |
| ETTh1 / ETTh1.onehot_future | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.441307 | 0.441307 |
| ETTh1 / ETTh1.onehot_future | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.165952 | 0.255973 |
| ETTh1 / ETTh1.point_only | chronos2 | 8/8 | q0.5_median | mae | 1.266476 | 1.266476 |
| ETTh1 / ETTh1.point_only | chronos2 | 8/8 | q0.5_median | rmse | 1.691793 | 1.586612 |
| ETTh1 / ETTh1.point_only | chronos2 | 0/8 | q0.5_median | mean_pinball_loss | N/A | N/A |
| ETTh1 / ETTh1.point_only | chronos2 | 0/8 | q0.5_median | mean_weighted_quantile_loss | N/A | N/A |
| ETTh2 / ETTh2.target_only | chronos2 | 8/8 | q0.5_median | mae | 2.260371 | 2.260371 |
| ETTh2 / ETTh2.target_only | chronos2 | 8/8 | q0.5_median | rmse | 3.343481 | 2.766820 |
| ETTh2 / ETTh2.target_only | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.746563 | 0.746563 |
| ETTh2 / ETTh2.target_only | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.088900 | 0.141787 |
| ETTh2 / ETTh2.past_measurements | chronos2 | 8/8 | q0.5_median | mae | 2.529980 | 2.529980 |
| ETTh2 / ETTh2.past_measurements | chronos2 | 8/8 | q0.5_median | rmse | 3.361430 | 3.089960 |
| ETTh2 / ETTh2.past_measurements | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.761992 | 0.761992 |
| ETTh2 / ETTh2.past_measurements | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.090737 | 0.142898 |
| ETTh2 / ETTh2.cyclic_history | chronos2 | 8/8 | q0.5_median | mae | 2.567301 | 2.567301 |
| ETTh2 / ETTh2.cyclic_history | chronos2 | 8/8 | q0.5_median | rmse | 3.438828 | 3.125996 |
| ETTh2 / ETTh2.cyclic_history | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.785391 | 0.785391 |
| ETTh2 / ETTh2.cyclic_history | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.093523 | 0.147133 |
| ETTh2 / ETTh2.cyclic_future | chronos2 | 8/8 | q0.5_median | mae | 2.647417 | 2.647417 |
| ETTh2 / ETTh2.cyclic_future | chronos2 | 8/8 | q0.5_median | rmse | 3.501857 | 3.187685 |
| ETTh2 / ETTh2.cyclic_future | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.798796 | 0.798796 |
| ETTh2 / ETTh2.cyclic_future | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.095120 | 0.164712 |
| ETTh2 / ETTh2.onehot_history | chronos2 | 8/8 | q0.5_median | mae | 2.510846 | 2.510846 |
| ETTh2 / ETTh2.onehot_history | chronos2 | 8/8 | q0.5_median | rmse | 3.485112 | 3.065658 |
| ETTh2 / ETTh2.onehot_history | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.778650 | 0.778650 |
| ETTh2 / ETTh2.onehot_history | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.092721 | 0.136909 |
| ETTh2 / ETTh2.onehot_future | chronos2 | 8/8 | q0.5_median | mae | 2.394108 | 2.394108 |
| ETTh2 / ETTh2.onehot_future | chronos2 | 8/8 | q0.5_median | rmse | 3.249734 | 2.894224 |
| ETTh2 / ETTh2.onehot_future | chronos2 | 8/8 | q0.5_median | mean_pinball_loss | 0.724569 | 0.724569 |
| ETTh2 / ETTh2.onehot_future | chronos2 | 8/8 | q0.5_median | mean_weighted_quantile_loss | 0.086281 | 0.126737 |
| ETTh2 / ETTh2.point_only | chronos2 | 8/8 | q0.5_median | mae | 2.260371 | 2.260371 |
| ETTh2 / ETTh2.point_only | chronos2 | 8/8 | q0.5_median | rmse | 3.343481 | 2.766820 |
| ETTh2 / ETTh2.point_only | chronos2 | 0/8 | q0.5_median | mean_pinball_loss | N/A | N/A |
| ETTh2 / ETTh2.point_only | chronos2 | 0/8 | q0.5_median | mean_weighted_quantile_loss | N/A | N/A |
| ETTh1 / ETTh1.target_only | last_value | 8/8 | last_observation | mae | 1.271542 | 1.271542 |
| ETTh1 / ETTh1.target_only | last_value | 8/8 | last_observation | rmse | 1.694440 | 1.573036 |
| ETTh1 / ETTh1.target_only | last_value | 8/8 | last_observation | mean_pinball_loss | 0.505446 | 0.505446 |
| ETTh1 / ETTh1.target_only | last_value | 8/8 | last_observation | mean_weighted_quantile_loss | 0.190071 | 0.280649 |
| ETTh2 / ETTh2.target_only | last_value | 8/8 | last_observation | mae | 2.158391 | 2.158391 |
| ETTh2 / ETTh2.target_only | last_value | 8/8 | last_observation | rmse | 2.614591 | 2.476570 |
| ETTh2 / ETTh2.target_only | last_value | 8/8 | last_observation | mean_pinball_loss | 0.794688 | 0.794688 |
| ETTh2 / ETTh2.target_only | last_value | 8/8 | last_observation | mean_weighted_quantile_loss | 0.094630 | 0.159823 |
| ETTh1 / ETTh1.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | mae | 2.043359 | 2.043359 |
| ETTh1 / ETTh1.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | rmse | 2.465861 | 2.359198 |
| ETTh1 / ETTh1.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | mean_pinball_loss | 0.744800 | 0.744800 |
| ETTh1 / ETTh1.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | mean_weighted_quantile_loss | 0.280079 | 0.345745 |
| ETTh2 / ETTh2.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | mae | 3.155076 | 3.155076 |
| ETTh2 / ETTh2.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | rmse | 4.042150 | 3.598088 |
| ETTh2 / ETTh2.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | mean_pinball_loss | 1.098174 | 1.098174 |
| ETTh2 / ETTh2.target_only | seasonal_naive | 8/8 | seasonal_lag_observation | mean_weighted_quantile_loss | 0.130769 | 0.162200 |

## Paired comparisons

Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.

| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |
| --- | --- | --- | --- | --- |
| ETTh1.target_only-to-past_measurements | mae | 8/8 | -0.002321 | 4 / 0 / 4 |
| ETTh1.target_only-to-past_measurements | rmse | 8/8 | -0.032080 | 4 / 0 / 4 |
| ETTh1.target_only-to-past_measurements | mean_pinball_loss | 8/8 | -0.027569 | 5 / 0 / 3 |
| ETTh1.target_only-to-past_measurements | mean_weighted_quantile_loss | 8/8 | -0.019937 | 5 / 0 / 3 |
| ETTh1.cyclic_history-to-cyclic_future | mae | 8/8 | +0.067711 | 4 / 0 / 4 |
| ETTh1.cyclic_history-to-cyclic_future | rmse | 8/8 | +0.062939 | 4 / 0 / 4 |
| ETTh1.cyclic_history-to-cyclic_future | mean_pinball_loss | 8/8 | +0.034601 | 3 / 0 / 5 |
| ETTh1.cyclic_history-to-cyclic_future | mean_weighted_quantile_loss | 8/8 | +0.050422 | 3 / 0 / 5 |
| ETTh1.onehot_history-to-onehot_future | mae | 8/8 | +0.000379 | 6 / 0 / 2 |
| ETTh1.onehot_history-to-onehot_future | rmse | 8/8 | +0.009323 | 5 / 0 / 3 |
| ETTh1.onehot_history-to-onehot_future | mean_pinball_loss | 8/8 | -0.006895 | 5 / 0 / 3 |
| ETTh1.onehot_history-to-onehot_future | mean_weighted_quantile_loss | 8/8 | -0.007164 | 5 / 0 / 3 |
| ETTh1.cyclic_future-to-onehot_future | mae | 8/8 | -0.135686 | 6 / 0 / 2 |
| ETTh1.cyclic_future-to-onehot_future | rmse | 8/8 | -0.122989 | 6 / 0 / 2 |
| ETTh1.cyclic_future-to-onehot_future | mean_pinball_loss | 8/8 | -0.059279 | 6 / 0 / 2 |
| ETTh1.cyclic_future-to-onehot_future | mean_weighted_quantile_loss | 8/8 | -0.070165 | 6 / 0 / 2 |
| ETTh1.last_value-to-chronos2 | mae | 8/8 | -0.005065 | 3 / 0 / 5 |
| ETTh1.last_value-to-chronos2 | rmse | 8/8 | +0.013575 | 3 / 0 / 5 |
| ETTh1.last_value-to-chronos2 | mean_pinball_loss | 8/8 | -0.052222 | 4 / 0 / 4 |
| ETTh1.last_value-to-chronos2 | mean_weighted_quantile_loss | 8/8 | -0.013289 | 4 / 0 / 4 |
| ETTh1.seasonal_naive-to-chronos2 | mae | 8/8 | -0.776883 | 6 / 0 / 2 |
| ETTh1.seasonal_naive-to-chronos2 | rmse | 8/8 | -0.772587 | 6 / 0 / 2 |
| ETTh1.seasonal_naive-to-chronos2 | mean_pinball_loss | 8/8 | -0.291576 | 6 / 0 / 2 |
| ETTh1.seasonal_naive-to-chronos2 | mean_weighted_quantile_loss | 8/8 | -0.078384 | 6 / 0 / 2 |
| ETTh2.target_only-to-past_measurements | mae | 8/8 | +0.269609 | 4 / 0 / 4 |
| ETTh2.target_only-to-past_measurements | rmse | 8/8 | +0.323141 | 4 / 0 / 4 |
| ETTh2.target_only-to-past_measurements | mean_pinball_loss | 8/8 | +0.015429 | 4 / 0 / 4 |
| ETTh2.target_only-to-past_measurements | mean_weighted_quantile_loss | 8/8 | +0.001111 | 4 / 0 / 4 |
| ETTh2.cyclic_history-to-cyclic_future | mae | 8/8 | +0.080116 | 4 / 0 / 4 |
| ETTh2.cyclic_history-to-cyclic_future | rmse | 8/8 | +0.061689 | 4 / 0 / 4 |
| ETTh2.cyclic_history-to-cyclic_future | mean_pinball_loss | 8/8 | +0.013405 | 4 / 0 / 4 |
| ETTh2.cyclic_history-to-cyclic_future | mean_weighted_quantile_loss | 8/8 | +0.017579 | 4 / 0 / 4 |
| ETTh2.onehot_history-to-onehot_future | mae | 8/8 | -0.116738 | 5 / 0 / 3 |
| ETTh2.onehot_history-to-onehot_future | rmse | 8/8 | -0.171433 | 5 / 0 / 3 |
| ETTh2.onehot_history-to-onehot_future | mean_pinball_loss | 8/8 | -0.054081 | 6 / 0 / 2 |
| ETTh2.onehot_history-to-onehot_future | mean_weighted_quantile_loss | 8/8 | -0.010173 | 6 / 0 / 2 |
| ETTh2.cyclic_future-to-onehot_future | mae | 8/8 | -0.253309 | 6 / 0 / 2 |
| ETTh2.cyclic_future-to-onehot_future | rmse | 8/8 | -0.293460 | 5 / 0 / 3 |
| ETTh2.cyclic_future-to-onehot_future | mean_pinball_loss | 8/8 | -0.074227 | 5 / 0 / 3 |
| ETTh2.cyclic_future-to-onehot_future | mean_weighted_quantile_loss | 8/8 | -0.037976 | 5 / 0 / 3 |
| ETTh2.last_value-to-chronos2 | mae | 8/8 | +0.101980 | 4 / 0 / 4 |
| ETTh2.last_value-to-chronos2 | rmse | 8/8 | +0.290249 | 4 / 0 / 4 |
| ETTh2.last_value-to-chronos2 | mean_pinball_loss | 8/8 | -0.048125 | 5 / 0 / 3 |
| ETTh2.last_value-to-chronos2 | mean_weighted_quantile_loss | 8/8 | -0.018036 | 5 / 0 / 3 |
| ETTh2.seasonal_naive-to-chronos2 | mae | 8/8 | -0.894705 | 3 / 0 / 5 |
| ETTh2.seasonal_naive-to-chronos2 | rmse | 8/8 | -0.831268 | 3 / 0 / 5 |
| ETTh2.seasonal_naive-to-chronos2 | mean_pinball_loss | 8/8 | -0.351611 | 4 / 0 / 4 |
| ETTh2.seasonal_naive-to-chronos2 | mean_weighted_quantile_loss | 8/8 | -0.020413 | 4 / 0 / 4 |

## Execution costs

Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.

| Model | Cold calls / seconds | Warm calls | Warm median seconds |
| --- | --- | --- | --- |
| chronos2 | 1 / 3.973176 | 111 | 0.233576 |
| last_value | 1 / 0.003126 | 15 | 0.002054 |
| seasonal_naive | 1 / 0.002028 | 15 | 0.002029 |

## Error by prediction step and target

| Case | Model | Target | Steps | Windows | MAE | RMSE | Bias |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ETTh1.target_only | chronos2 | OT | 1–6 | 8/8 | 0.800021 | 1.082308 | -0.157738 |
| ETTh1.target_only | chronos2 | OT | 7–12 | 8/8 | 1.749775 | 2.176952 | -0.388574 |
| ETTh1.target_only | chronos2 | OT | 13–18 | 8/8 | 1.552370 | 1.941579 | 0.134559 |
| ETTh1.target_only | chronos2 | OT | 19–24 | 8/8 | 0.963739 | 1.329817 | -0.273838 |
| ETTh1.past_measurements | chronos2 | OT | 1–6 | 8/8 | 0.850216 | 1.131875 | 0.075472 |
| ETTh1.past_measurements | chronos2 | OT | 7–12 | 8/8 | 1.794685 | 2.153490 | -0.040859 |
| ETTh1.past_measurements | chronos2 | OT | 13–18 | 8/8 | 1.439344 | 1.884932 | 0.579026 |
| ETTh1.past_measurements | chronos2 | OT | 19–24 | 8/8 | 0.972377 | 1.192149 | 0.259734 |
| ETTh1.cyclic_history | chronos2 | OT | 1–6 | 8/8 | 0.843387 | 1.120253 | 0.042883 |
| ETTh1.cyclic_history | chronos2 | OT | 7–12 | 8/8 | 1.847567 | 2.214560 | -0.030645 |
| ETTh1.cyclic_history | chronos2 | OT | 13–18 | 8/8 | 1.558748 | 1.978795 | 0.422379 |
| ETTh1.cyclic_history | chronos2 | OT | 19–24 | 8/8 | 1.033538 | 1.268948 | 0.072507 |
| ETTh1.cyclic_future | chronos2 | OT | 1–6 | 8/8 | 0.879297 | 1.147583 | 0.080821 |
| ETTh1.cyclic_future | chronos2 | OT | 7–12 | 8/8 | 1.899560 | 2.289607 | 0.021637 |
| ETTh1.cyclic_future | chronos2 | OT | 13–18 | 8/8 | 1.652191 | 2.140280 | 0.506125 |
| ETTh1.cyclic_future | chronos2 | OT | 19–24 | 8/8 | 1.123034 | 1.432933 | 0.198049 |
| ETTh1.onehot_history | chronos2 | OT | 1–6 | 8/8 | 0.760201 | 1.058050 | 0.057087 |
| ETTh1.onehot_history | chronos2 | OT | 7–12 | 8/8 | 1.723924 | 2.144640 | -0.079222 |
| ETTh1.onehot_history | chronos2 | OT | 13–18 | 8/8 | 1.471033 | 1.887972 | 0.298207 |
| ETTh1.onehot_history | chronos2 | OT | 19–24 | 8/8 | 1.054663 | 1.243964 | 0.071679 |
| ETTh1.onehot_future | chronos2 | OT | 1–6 | 8/8 | 0.758637 | 1.058603 | 0.076563 |
| ETTh1.onehot_future | chronos2 | OT | 7–12 | 8/8 | 1.711271 | 2.112760 | -0.008745 |
| ETTh1.onehot_future | chronos2 | OT | 13–18 | 8/8 | 1.475755 | 1.888844 | 0.354947 |
| ETTh1.onehot_future | chronos2 | OT | 19–24 | 8/8 | 1.065675 | 1.252068 | 0.121135 |
| ETTh1.point_only | chronos2 | OT | 1–6 | 8/8 | 0.800021 | 1.082308 | -0.157738 |
| ETTh1.point_only | chronos2 | OT | 7–12 | 8/8 | 1.749775 | 2.176952 | -0.388574 |
| ETTh1.point_only | chronos2 | OT | 13–18 | 8/8 | 1.552370 | 1.941579 | 0.134559 |
| ETTh1.point_only | chronos2 | OT | 19–24 | 8/8 | 0.963739 | 1.329817 | -0.273838 |
| ETTh2.target_only | chronos2 | OT | 1–6 | 8/8 | 0.603574 | 0.770089 | 0.222563 |
| ETTh2.target_only | chronos2 | OT | 7–12 | 8/8 | 1.687252 | 2.261793 | 0.863217 |
| ETTh2.target_only | chronos2 | OT | 13–18 | 8/8 | 3.896379 | 5.025745 | 2.870952 |
| ETTh2.target_only | chronos2 | OT | 19–24 | 8/8 | 2.854279 | 3.707912 | 2.046468 |
| ETTh2.past_measurements | chronos2 | OT | 1–6 | 8/8 | 0.658037 | 0.928928 | 0.377175 |
| ETTh2.past_measurements | chronos2 | OT | 7–12 | 8/8 | 1.961494 | 2.532948 | 1.235659 |
| ETTh2.past_measurements | chronos2 | OT | 13–18 | 8/8 | 4.541156 | 5.097087 | 2.578065 |
| ETTh2.past_measurements | chronos2 | OT | 19–24 | 8/8 | 2.959231 | 3.455116 | 1.955628 |
| ETTh2.cyclic_history | chronos2 | OT | 1–6 | 8/8 | 0.657649 | 0.903302 | 0.368066 |
| ETTh2.cyclic_history | chronos2 | OT | 7–12 | 8/8 | 1.957230 | 2.584426 | 1.321564 |
| ETTh2.cyclic_history | chronos2 | OT | 13–18 | 8/8 | 4.529965 | 5.213122 | 2.770777 |
| ETTh2.cyclic_history | chronos2 | OT | 19–24 | 8/8 | 3.124359 | 3.553912 | 2.117212 |
| ETTh2.cyclic_future | chronos2 | OT | 1–6 | 8/8 | 0.753084 | 1.002517 | 0.475656 |
| ETTh2.cyclic_future | chronos2 | OT | 7–12 | 8/8 | 2.076811 | 2.726068 | 1.444609 |
| ETTh2.cyclic_future | chronos2 | OT | 13–18 | 8/8 | 4.544128 | 5.227043 | 2.856667 |
| ETTh2.cyclic_future | chronos2 | OT | 19–24 | 8/8 | 3.215644 | 3.646030 | 2.232793 |
| ETTh2.onehot_history | chronos2 | OT | 1–6 | 8/8 | 0.651869 | 0.870210 | 0.278328 |
| ETTh2.onehot_history | chronos2 | OT | 7–12 | 8/8 | 1.960439 | 2.563996 | 1.184188 |
| ETTh2.onehot_history | chronos2 | OT | 13–18 | 8/8 | 4.467437 | 5.362463 | 3.028470 |
| ETTh2.onehot_history | chronos2 | OT | 19–24 | 8/8 | 2.963636 | 3.535062 | 2.114914 |
| ETTh2.onehot_future | chronos2 | OT | 1–6 | 8/8 | 0.759893 | 1.003251 | 0.245392 |
| ETTh2.onehot_future | chronos2 | OT | 7–12 | 8/8 | 1.937327 | 2.519769 | 1.142075 |
| ETTh2.onehot_future | chronos2 | OT | 13–18 | 8/8 | 4.156814 | 4.978121 | 2.707555 |
| ETTh2.onehot_future | chronos2 | OT | 19–24 | 8/8 | 2.722396 | 3.178938 | 1.927756 |
| ETTh2.point_only | chronos2 | OT | 1–6 | 8/8 | 0.603574 | 0.770089 | 0.222563 |
| ETTh2.point_only | chronos2 | OT | 7–12 | 8/8 | 1.687252 | 2.261793 | 0.863217 |
| ETTh2.point_only | chronos2 | OT | 13–18 | 8/8 | 3.896379 | 5.025745 | 2.870952 |
| ETTh2.point_only | chronos2 | OT | 19–24 | 8/8 | 2.854279 | 3.707912 | 2.046468 |
| ETTh1.target_only | last_value | OT | 1–6 | 8/8 | 0.781229 | 1.122589 | 0.080438 |
| ETTh1.target_only | last_value | OT | 7–12 | 8/8 | 1.692917 | 2.126709 | -0.186292 |
| ETTh1.target_only | last_value | OT | 13–18 | 8/8 | 1.382229 | 1.859336 | -0.458896 |
| ETTh1.target_only | last_value | OT | 19–24 | 8/8 | 1.229792 | 1.498092 | -0.529167 |
| ETTh2.target_only | last_value | OT | 1–6 | 8/8 | 1.423761 | 1.674407 | 1.240636 |
| ETTh2.target_only | last_value | OT | 7–12 | 8/8 | 2.334636 | 2.622618 | 1.611365 |
| ETTh2.target_only | last_value | OT | 13–18 | 8/8 | 2.774063 | 3.466274 | -0.933750 |
| ETTh2.target_only | last_value | OT | 19–24 | 8/8 | 2.101104 | 2.376451 | 0.608938 |
| ETTh1.target_only | seasonal_naive | OT | 1–6 | 8/8 | 2.125021 | 2.547809 | 0.914521 |
| ETTh1.target_only | seasonal_naive | OT | 7–12 | 8/8 | 2.658479 | 2.995034 | 0.451396 |
| ETTh1.target_only | seasonal_naive | OT | 13–18 | 8/8 | 1.969792 | 2.323966 | 0.460125 |
| ETTh1.target_only | seasonal_naive | OT | 19–24 | 8/8 | 1.420146 | 1.859971 | -0.101146 |
| ETTh2.target_only | seasonal_naive | OT | 1–6 | 8/8 | 2.952500 | 3.425298 | -0.654604 |
| ETTh2.target_only | seasonal_naive | OT | 7–12 | 8/8 | 2.984573 | 3.804122 | 0.485240 |
| ETTh2.target_only | seasonal_naive | OT | 13–18 | 8/8 | 3.872594 | 5.391075 | 2.737448 |
| ETTh2.target_only | seasonal_naive | OT | 19–24 | 8/8 | 2.810635 | 3.176191 | 1.529010 |

## Failures

None.

## Scope and replay

Probabilistic availability and native forecast semantics are saved in report.json. A point-only forecast leaves quantile metrics explicitly not applicable; baseline quantiles may be synthetic.

Replay recomputes legal windows from retained source CSVs, verifies the frozen plan and durable events, and scores the committed predictions without loading a model. report.json contains record IDs, full paired results and metric status counts.

Scalar counts are not independent sample sizes. No significance claim is made; repeated inference is not an additional statistical sample.

- ETTh1 outcomes and origins were inspected in the earlier pilot; these windows are a replication, not untouched confirmatory data.
- ETTh2 shares the same original data repository and application domain; this is not cross-domain generalization.
- Checkpoint pretraining overlap is unknown. No fitting, tuning or checkpoint selection uses these windows.
- Eight origins per source. Temporal dependence is possible despite nonoverlapping forecast windows; no significance test or independent-step confidence interval.
- One-hot increases covariate count from 4 to 31; representation and group size change together, so encoding alone is not isolated.
- Static features, joint multi-series inference, genuine baseline training and an official benchmark population remain outside this study.
