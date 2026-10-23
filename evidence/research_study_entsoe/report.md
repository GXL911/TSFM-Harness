# entsoe-two-zone-october-2025-sdac



Planned cells: **140**. Status counts: `{'evaluated': 140}`.

Required metric and execution completeness is checked per model run in report.json. This automatic completeness check is separate from project acceptance review.

## Scores

Micro pools sufficient statistics; macro averages window scores. Sources stay separate. Missing or undefined metrics keep their denominators.

| Source / case | Model | Windows | Point source | Metric | Micro | Window macro |
| --- | --- | --- | --- | --- | --- | --- |
| DE_LU-native / DE_LU-native-T | last | 7/7 | last_observation | mae | 29.226250 | 29.226250 |
| DE_LU-native / DE_LU-native-T | last | 7/7 | last_observation | rmse | 40.955918 | 36.218244 |
| DE_LU-hourly / DE_LU-hourly-T | last | 7/7 | last_observation | mae | 27.955268 | 27.955268 |
| DE_LU-hourly / DE_LU-hourly-T | last | 7/7 | last_observation | rmse | 39.155297 | 34.033150 |
| FR-native / FR-native-T | last | 7/7 | last_observation | mae | 25.029896 | 25.029896 |
| FR-native / FR-native-T | last | 7/7 | last_observation | rmse | 35.579899 | 33.469075 |
| FR-hourly / FR-hourly-T | last | 7/7 | last_observation | mae | 24.036235 | 24.036235 |
| FR-hourly / FR-hourly-T | last | 7/7 | last_observation | rmse | 33.185346 | 31.099893 |
| DE_LU-native / DE_LU-native-T | native-daily | 7/7 | seasonal_lag_observation | mae | 29.209911 | 29.209911 |
| DE_LU-native / DE_LU-native-T | native-daily | 7/7 | seasonal_lag_observation | rmse | 41.181199 | 35.960759 |
| FR-native / FR-native-T | native-daily | 7/7 | seasonal_lag_observation | mae | 22.938095 | 22.938095 |
| FR-native / FR-native-T | native-daily | 7/7 | seasonal_lag_observation | rmse | 31.361170 | 29.463094 |
| DE_LU-native / DE_LU-native-T | native-weekly | 7/7 | seasonal_lag_observation | mae | 48.935729 | 48.935729 |
| DE_LU-native / DE_LU-native-T | native-weekly | 7/7 | seasonal_lag_observation | rmse | 59.694897 | 55.596016 |
| FR-native / FR-native-T | native-weekly | 7/7 | seasonal_lag_observation | mae | 35.873036 | 35.873036 |
| FR-native / FR-native-T | native-weekly | 7/7 | seasonal_lag_observation | rmse | 44.279531 | 41.566955 |
| DE_LU-hourly / DE_LU-hourly-T | hourly-daily | 7/7 | seasonal_lag_observation | mae | 28.704792 | 28.704792 |
| DE_LU-hourly / DE_LU-hourly-T | hourly-daily | 7/7 | seasonal_lag_observation | rmse | 40.407009 | 34.941128 |
| FR-hourly / FR-hourly-T | hourly-daily | 7/7 | seasonal_lag_observation | mae | 22.164702 | 22.164702 |
| FR-hourly / FR-hourly-T | hourly-daily | 7/7 | seasonal_lag_observation | rmse | 30.092751 | 27.892290 |
| DE_LU-hourly / DE_LU-hourly-T | hourly-weekly | 7/7 | seasonal_lag_observation | mae | 48.134956 | 48.134956 |
| DE_LU-hourly / DE_LU-hourly-T | hourly-weekly | 7/7 | seasonal_lag_observation | rmse | 58.333256 | 53.822853 |
| FR-hourly / FR-hourly-T | hourly-weekly | 7/7 | seasonal_lag_observation | mae | 34.905298 | 34.905298 |
| FR-hourly / FR-hourly-T | hourly-weekly | 7/7 | seasonal_lag_observation | rmse | 42.967434 | 39.956707 |
| DE_LU-native / DE_LU-native-H | chronos2 | 7/7 | q0.5_median | mae | 25.275661 | 25.275661 |
| DE_LU-native / DE_LU-native-H | chronos2 | 7/7 | q0.5_median | rmse | 36.567205 | 31.597554 |
| DE_LU-native / DE_LU-native-F | chronos2 | 7/7 | q0.5_median | mae | 27.231770 | 27.231770 |
| DE_LU-native / DE_LU-native-F | chronos2 | 7/7 | q0.5_median | rmse | 35.766302 | 32.713068 |
| DE_LU-hourly / DE_LU-hourly-H | chronos2 | 7/7 | q0.5_median | mae | 26.139207 | 26.139207 |
| DE_LU-hourly / DE_LU-hourly-H | chronos2 | 7/7 | q0.5_median | rmse | 36.536310 | 31.564942 |
| DE_LU-hourly / DE_LU-hourly-F | chronos2 | 7/7 | q0.5_median | mae | 28.412463 | 28.412463 |
| DE_LU-hourly / DE_LU-hourly-F | chronos2 | 7/7 | q0.5_median | rmse | 35.225639 | 33.058392 |
| FR-native / FR-native-H | chronos2 | 7/7 | q0.5_median | mae | 19.629061 | 19.629061 |
| FR-native / FR-native-H | chronos2 | 7/7 | q0.5_median | rmse | 26.881907 | 25.017350 |
| FR-native / FR-native-F | chronos2 | 7/7 | q0.5_median | mae | 19.298071 | 19.298071 |
| FR-native / FR-native-F | chronos2 | 7/7 | q0.5_median | rmse | 25.317871 | 24.111723 |
| FR-hourly / FR-hourly-H | chronos2 | 7/7 | q0.5_median | mae | 20.746368 | 20.746368 |
| FR-hourly / FR-hourly-H | chronos2 | 7/7 | q0.5_median | rmse | 26.957606 | 25.871839 |
| FR-hourly / FR-hourly-F | chronos2 | 7/7 | q0.5_median | mae | 19.781765 | 19.781765 |
| FR-hourly / FR-hourly-F | chronos2 | 7/7 | q0.5_median | rmse | 25.159838 | 24.419546 |

## Paired comparisons

Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.

| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |
| --- | --- | --- | --- | --- |
| DE_LU-native-future-calendar | mae | 7/7 | +1.956109 | 2 / 0 / 5 |
| DE_LU-native-future-calendar | rmse | 7/7 | +1.115514 | 2 / 0 / 5 |
| DE_LU-hourly-future-calendar | mae | 7/7 | +2.273256 | 3 / 0 / 4 |
| DE_LU-hourly-future-calendar | rmse | 7/7 | +1.493449 | 3 / 0 / 4 |
| FR-native-future-calendar | mae | 7/7 | -0.330990 | 4 / 0 / 3 |
| FR-native-future-calendar | rmse | 7/7 | -0.905628 | 3 / 0 / 4 |
| FR-hourly-future-calendar | mae | 7/7 | -0.964603 | 3 / 0 / 4 |
| FR-hourly-future-calendar | rmse | 7/7 | -1.452293 | 3 / 0 / 4 |

## Execution costs

Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.

| Model | Cold calls / seconds | Warm calls | Warm median seconds |
| --- | --- | --- | --- |
| last | 1 / 0.031000 | 27 | 0.000000 |
| native-daily | 1 / 0.015000 | 13 | 0.000000 |
| native-weekly | 1 / 0.000000 | 13 | 0.015000 |
| hourly-daily | 1 / 0.000000 | 13 | 0.000000 |
| hourly-weekly | 1 / 0.015000 | 13 | 0.000000 |
| chronos2 | 1 / 12.968000 | 55 | 0.250000 |

## Error by prediction step and target

| Case | Model | Target | Steps | Windows | MAE | RMSE | Bias |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DE_LU-native-T | last | price | 1–4 | 7/7 | 9.824643 | 15.903879 | 7.789643 |
| DE_LU-native-T | last | price | 5–8 | 7/7 | 12.537143 | 18.697280 | 12.537143 |
| DE_LU-native-T | last | price | 9–12 | 7/7 | 15.335358 | 21.542754 | 15.335358 |
| DE_LU-native-T | last | price | 13–16 | 7/7 | 18.205358 | 25.327167 | 18.205358 |
| DE_LU-native-T | last | price | 17–20 | 7/7 | 18.763929 | 25.448697 | 18.685358 |
| DE_LU-native-T | last | price | 21–24 | 7/7 | 15.985357 | 21.684128 | 11.692500 |
| DE_LU-native-T | last | price | 25–28 | 7/7 | 22.096071 | 31.614868 | -6.511071 |
| DE_LU-native-T | last | price | 29–32 | 7/7 | 26.117143 | 38.062003 | -23.220000 |
| DE_LU-native-T | last | price | 33–36 | 7/7 | 31.744643 | 44.722399 | -29.516071 |
| DE_LU-native-T | last | price | 37–40 | 7/7 | 29.948214 | 43.651170 | -24.058928 |
| DE_LU-native-T | last | price | 41–44 | 7/7 | 27.447500 | 42.474575 | -14.264642 |
| DE_LU-native-T | last | price | 45–48 | 7/7 | 32.124643 | 47.168476 | -3.940357 |
| DE_LU-native-T | last | price | 49–52 | 7/7 | 34.949286 | 47.909958 | 4.157143 |
| DE_LU-native-T | last | price | 53–56 | 7/7 | 34.657143 | 47.555126 | 4.660715 |
| DE_LU-native-T | last | price | 57–60 | 7/7 | 33.243214 | 44.043065 | -1.989642 |
| DE_LU-native-T | last | price | 61–64 | 7/7 | 35.263928 | 45.253973 | -12.926071 |
| DE_LU-native-T | last | price | 65–68 | 7/7 | 34.982857 | 47.665290 | -25.177142 |
| DE_LU-native-T | last | price | 69–72 | 7/7 | 41.996785 | 53.433095 | -40.941785 |
| DE_LU-native-T | last | price | 73–76 | 7/7 | 55.120357 | 64.109686 | -55.087500 |
| DE_LU-native-T | last | price | 77–80 | 7/7 | 53.152142 | 60.003983 | -53.152142 |
| DE_LU-native-T | last | price | 81–84 | 7/7 | 38.155357 | 46.314089 | -37.601785 |
| DE_LU-native-T | last | price | 85–88 | 7/7 | 27.898928 | 36.506885 | -24.016071 |
| DE_LU-native-T | last | price | 89–92 | 7/7 | 26.613928 | 34.300995 | -19.733214 |
| DE_LU-native-T | last | price | 93–96 | 7/7 | 25.266071 | 31.815259 | -11.886785 |
| DE_LU-hourly-T | last | price | 1–4 | 7/7 | 20.410447 | 26.973654 | 20.410447 |
| DE_LU-hourly-T | last | price | 5–8 | 7/7 | 22.537589 | 30.051894 | 7.105268 |
| DE_LU-hourly-T | last | price | 9–12 | 7/7 | 27.391607 | 41.560424 | -11.001428 |
| DE_LU-hourly-T | last | price | 13–16 | 7/7 | 33.351250 | 46.091456 | 5.419108 |
| DE_LU-hourly-T | last | price | 17–20 | 7/7 | 39.669464 | 51.047643 | -36.646071 |
| DE_LU-hourly-T | last | price | 21–24 | 7/7 | 24.371249 | 33.325309 | -16.365892 |
| FR-native-T | last | price | 1–4 | 7/7 | 9.963214 | 17.091746 | 6.951786 |
| FR-native-T | last | price | 5–8 | 7/7 | 12.168929 | 17.213983 | 10.870357 |
| FR-native-T | last | price | 9–12 | 7/7 | 15.550000 | 21.317283 | 12.788571 |
| FR-native-T | last | price | 13–16 | 7/7 | 16.772500 | 23.073003 | 16.062500 |
| FR-native-T | last | price | 17–20 | 7/7 | 16.342143 | 22.991908 | 16.052143 |
| FR-native-T | last | price | 21–24 | 7/7 | 10.355714 | 14.344146 | 8.450000 |
| FR-native-T | last | price | 25–28 | 7/7 | 10.525714 | 14.679498 | -3.860000 |
| FR-native-T | last | price | 29–32 | 7/7 | 23.802857 | 32.259561 | -21.902857 |
| FR-native-T | last | price | 33–36 | 7/7 | 33.313214 | 43.705860 | -32.081072 |
| FR-native-T | last | price | 37–40 | 7/7 | 28.383929 | 38.952557 | -25.969643 |
| FR-native-T | last | price | 41–44 | 7/7 | 21.014644 | 29.738519 | -13.481786 |
| FR-native-T | last | price | 45–48 | 7/7 | 17.007858 | 23.084409 | 0.465000 |
| FR-native-T | last | price | 49–52 | 7/7 | 16.406072 | 23.325820 | 5.646786 |
| FR-native-T | last | price | 53–56 | 7/7 | 16.903572 | 23.073790 | 8.510000 |
| FR-native-T | last | price | 57–60 | 7/7 | 16.963929 | 22.669185 | 5.136786 |
| FR-native-T | last | price | 61–64 | 7/7 | 18.121429 | 24.721314 | -4.951429 |
| FR-native-T | last | price | 65–68 | 7/7 | 22.027858 | 29.483189 | -17.589286 |
| FR-native-T | last | price | 69–72 | 7/7 | 38.898572 | 48.709167 | -38.898572 |
| FR-native-T | last | price | 73–76 | 7/7 | 66.447500 | 72.078253 | -66.447500 |
| FR-native-T | last | price | 77–80 | 7/7 | 64.620000 | 69.448774 | -63.287857 |
| FR-native-T | last | price | 81–84 | 7/7 | 46.364286 | 53.207450 | -45.349286 |
| FR-native-T | last | price | 85–88 | 7/7 | 31.392143 | 39.781736 | -26.292857 |
| FR-native-T | last | price | 89–92 | 7/7 | 24.898929 | 33.823063 | -19.171072 |
| FR-native-T | last | price | 93–96 | 7/7 | 22.472501 | 30.860054 | -9.128929 |
| FR-hourly-T | last | price | 1–4 | 7/7 | 18.698661 | 25.489624 | 18.417232 |
| FR-hourly-T | last | price | 5–8 | 7/7 | 17.461250 | 23.089903 | 6.433750 |
| FR-hourly-T | last | price | 9–12 | 7/7 | 21.720268 | 31.687081 | -11.017946 |
| FR-hourly-T | last | price | 13–16 | 7/7 | 19.153929 | 25.617279 | 10.334464 |
| FR-hourly-T | last | price | 17–20 | 7/7 | 41.002946 | 50.243678 | -39.806875 |
| FR-hourly-T | last | price | 21–24 | 7/7 | 26.180357 | 35.213569 | -18.236607 |
| DE_LU-native-T | native-daily | price | 1–4 | 7/7 | 25.165000 | 38.136360 | 3.465000 |
| DE_LU-native-T | native-daily | price | 5–8 | 7/7 | 24.206786 | 37.224168 | 4.018928 |
| DE_LU-native-T | native-daily | price | 9–12 | 7/7 | 23.063929 | 37.084317 | 4.052500 |
| DE_LU-native-T | native-daily | price | 13–16 | 7/7 | 20.636071 | 35.071717 | 2.547500 |
| DE_LU-native-T | native-daily | price | 17–20 | 7/7 | 18.904285 | 31.272176 | 1.943571 |
| DE_LU-native-T | native-daily | price | 21–24 | 7/7 | 20.228571 | 28.739001 | 1.072857 |
| DE_LU-native-T | native-daily | price | 25–28 | 7/7 | 28.844286 | 37.297193 | 0.439285 |
| DE_LU-native-T | native-daily | price | 29–32 | 7/7 | 33.505714 | 44.379963 | 0.334285 |
| DE_LU-native-T | native-daily | price | 33–36 | 7/7 | 33.272857 | 49.795092 | 0.655714 |
| DE_LU-native-T | native-daily | price | 37–40 | 7/7 | 32.258929 | 47.899211 | 2.284643 |
| DE_LU-native-T | native-daily | price | 41–44 | 7/7 | 32.950357 | 45.341103 | 5.292500 |
| DE_LU-native-T | native-daily | price | 45–48 | 7/7 | 35.989643 | 48.169044 | 8.928929 |
| DE_LU-native-T | native-daily | price | 49–52 | 7/7 | 36.028572 | 48.546678 | 9.445000 |
| DE_LU-native-T | native-daily | price | 53–56 | 7/7 | 37.905357 | 49.934484 | 9.088928 |
| DE_LU-native-T | native-daily | price | 57–60 | 7/7 | 36.737143 | 47.417799 | 4.579286 |
| DE_LU-native-T | native-daily | price | 61–64 | 7/7 | 38.263928 | 49.978584 | 0.932500 |
| DE_LU-native-T | native-daily | price | 65–68 | 7/7 | 41.137143 | 50.699326 | 0.464286 |
| DE_LU-native-T | native-daily | price | 69–72 | 7/7 | 33.809643 | 40.574947 | 1.021785 |
| DE_LU-native-T | native-daily | price | 73–76 | 7/7 | 30.758214 | 39.682100 | 1.321785 |
| DE_LU-native-T | native-daily | price | 77–80 | 7/7 | 24.653214 | 34.859046 | -2.436070 |
| DE_LU-native-T | native-daily | price | 81–84 | 7/7 | 24.011072 | 34.494664 | -5.094643 |
| DE_LU-native-T | native-daily | price | 85–88 | 7/7 | 24.162857 | 35.140142 | -4.114286 |
| DE_LU-native-T | native-daily | price | 89–92 | 7/7 | 22.731786 | 31.131508 | -1.277499 |
| DE_LU-native-T | native-daily | price | 93–96 | 7/7 | 21.812500 | 30.734429 | -4.943214 |
| FR-native-T | native-daily | price | 1–4 | 7/7 | 17.210357 | 22.816252 | -2.839643 |
| FR-native-T | native-daily | price | 5–8 | 7/7 | 15.786071 | 19.100394 | -3.684643 |
| FR-native-T | native-daily | price | 9–12 | 7/7 | 14.800357 | 19.096539 | -5.301786 |
| FR-native-T | native-daily | price | 13–16 | 7/7 | 13.441786 | 20.737002 | -4.338929 |
| FR-native-T | native-daily | price | 17–20 | 7/7 | 11.275714 | 18.051676 | -4.507857 |
| FR-native-T | native-daily | price | 21–24 | 7/7 | 10.168929 | 15.133802 | -8.379643 |
| FR-native-T | native-daily | price | 25–28 | 7/7 | 17.204643 | 21.430385 | -9.205357 |
| FR-native-T | native-daily | price | 29–32 | 7/7 | 32.910715 | 40.276016 | -9.537857 |
| FR-native-T | native-daily | price | 33–36 | 7/7 | 38.295001 | 48.639150 | -8.952857 |
| FR-native-T | native-daily | price | 37–40 | 7/7 | 33.034285 | 43.202918 | -6.386428 |
| FR-native-T | native-daily | price | 41–44 | 7/7 | 30.279286 | 37.995765 | -6.743572 |
| FR-native-T | native-daily | price | 45–48 | 7/7 | 27.894286 | 32.357368 | -2.450000 |
| FR-native-T | native-daily | price | 49–52 | 7/7 | 24.508572 | 31.196659 | -2.037143 |
| FR-native-T | native-daily | price | 53–56 | 7/7 | 23.387500 | 32.037051 | -2.716072 |
| FR-native-T | native-daily | price | 57–60 | 7/7 | 24.040357 | 32.748919 | -3.314643 |
| FR-native-T | native-daily | price | 61–64 | 7/7 | 27.238214 | 36.743406 | -4.851786 |
| FR-native-T | native-daily | price | 65–68 | 7/7 | 24.494643 | 30.814140 | -7.755357 |
| FR-native-T | native-daily | price | 69–72 | 7/7 | 24.586071 | 31.477284 | -11.633214 |
| FR-native-T | native-daily | price | 73–76 | 7/7 | 29.672143 | 37.642236 | -11.148572 |
| FR-native-T | native-daily | price | 77–80 | 7/7 | 23.284643 | 31.913034 | -8.017500 |
| FR-native-T | native-daily | price | 81–84 | 7/7 | 24.401429 | 32.037689 | -10.760714 |
| FR-native-T | native-daily | price | 85–88 | 7/7 | 24.168571 | 32.131011 | -7.550714 |
| FR-native-T | native-daily | price | 89–92 | 7/7 | 19.083572 | 28.930178 | -2.800714 |
| FR-native-T | native-daily | price | 93–96 | 7/7 | 19.347143 | 29.521841 | -2.380000 |
| DE_LU-native-T | native-weekly | price | 1–4 | 7/7 | 52.541786 | 61.753198 | 52.316786 |
| DE_LU-native-T | native-weekly | price | 5–8 | 7/7 | 52.968214 | 61.253467 | 52.940356 |
| DE_LU-native-T | native-weekly | price | 9–12 | 7/7 | 51.800000 | 60.976809 | 51.800000 |
| DE_LU-native-T | native-weekly | price | 13–16 | 7/7 | 53.703571 | 62.234945 | 53.703571 |
| DE_LU-native-T | native-weekly | price | 17–20 | 7/7 | 59.350357 | 66.336919 | 59.350357 |
| DE_LU-native-T | native-weekly | price | 21–24 | 7/7 | 59.100001 | 65.748808 | 59.100001 |
| DE_LU-native-T | native-weekly | price | 25–28 | 7/7 | 51.120357 | 61.539683 | 49.218928 |
| DE_LU-native-T | native-weekly | price | 29–32 | 7/7 | 47.701429 | 61.170561 | 46.378572 |
| DE_LU-native-T | native-weekly | price | 33–36 | 7/7 | 44.033214 | 59.543967 | 38.300358 |
| DE_LU-native-T | native-weekly | price | 37–40 | 7/7 | 42.897500 | 53.769290 | 30.953214 |
| DE_LU-native-T | native-weekly | price | 41–44 | 7/7 | 43.495000 | 51.507089 | 30.976429 |
| DE_LU-native-T | native-weekly | price | 45–48 | 7/7 | 48.661786 | 53.336955 | 30.860357 |
| DE_LU-native-T | native-weekly | price | 49–52 | 7/7 | 46.007500 | 53.031775 | 30.749643 |
| DE_LU-native-T | native-weekly | price | 53–56 | 7/7 | 41.521429 | 49.971479 | 30.835715 |
| DE_LU-native-T | native-weekly | price | 57–60 | 7/7 | 41.806072 | 50.230122 | 38.366071 |
| DE_LU-native-T | native-weekly | price | 61–64 | 7/7 | 47.725357 | 57.077553 | 42.740357 |
| DE_LU-native-T | native-weekly | price | 65–68 | 7/7 | 56.073215 | 66.453824 | 53.581786 |
| DE_LU-native-T | native-weekly | price | 69–72 | 7/7 | 67.742144 | 89.425587 | 65.447144 |
| DE_LU-native-T | native-weekly | price | 73–76 | 7/7 | 60.076073 | 77.955774 | 47.602500 |
| DE_LU-native-T | native-weekly | price | 77–80 | 7/7 | 43.456786 | 50.556198 | 23.798929 |
| DE_LU-native-T | native-weekly | price | 81–84 | 7/7 | 37.590714 | 45.066574 | 22.697143 |
| DE_LU-native-T | native-weekly | price | 85–88 | 7/7 | 36.513928 | 46.041941 | 27.708929 |
| DE_LU-native-T | native-weekly | price | 89–92 | 7/7 | 43.513572 | 52.431426 | 24.344286 |
| DE_LU-native-T | native-weekly | price | 93–96 | 7/7 | 45.057500 | 56.066202 | 24.581071 |
| FR-native-T | native-weekly | price | 1–4 | 7/7 | 46.413572 | 54.346951 | 20.805714 |
| FR-native-T | native-weekly | price | 5–8 | 7/7 | 42.400357 | 49.642452 | 20.381786 |
| FR-native-T | native-weekly | price | 9–12 | 7/7 | 38.672857 | 47.754382 | 19.144286 |
| FR-native-T | native-weekly | price | 13–16 | 7/7 | 35.675714 | 45.735214 | 19.043572 |
| FR-native-T | native-weekly | price | 17–20 | 7/7 | 33.380357 | 42.570193 | 18.313928 |
| FR-native-T | native-weekly | price | 21–24 | 7/7 | 41.330714 | 48.991287 | 25.184286 |
| FR-native-T | native-weekly | price | 25–28 | 7/7 | 43.994286 | 50.636511 | 28.377857 |
| FR-native-T | native-weekly | price | 29–32 | 7/7 | 43.767857 | 50.764099 | 25.635000 |
| FR-native-T | native-weekly | price | 33–36 | 7/7 | 40.551786 | 51.485961 | 20.676071 |
| FR-native-T | native-weekly | price | 37–40 | 7/7 | 34.663928 | 44.810281 | 10.928214 |
| FR-native-T | native-weekly | price | 41–44 | 7/7 | 29.653929 | 36.080341 | 7.153214 |
| FR-native-T | native-weekly | price | 45–48 | 7/7 | 20.101786 | 24.513773 | 11.214643 |
| FR-native-T | native-weekly | price | 49–52 | 7/7 | 24.684286 | 29.505409 | 12.148572 |
| FR-native-T | native-weekly | price | 53–56 | 7/7 | 20.379643 | 24.678166 | 7.788214 |
| FR-native-T | native-weekly | price | 57–60 | 7/7 | 19.223571 | 23.414982 | 1.072857 |
| FR-native-T | native-weekly | price | 61–64 | 7/7 | 27.193928 | 32.056706 | -8.458214 |
| FR-native-T | native-weekly | price | 65–68 | 7/7 | 29.053215 | 36.968616 | -12.060357 |
| FR-native-T | native-weekly | price | 69–72 | 7/7 | 37.092142 | 48.038558 | -9.990000 |
| FR-native-T | native-weekly | price | 73–76 | 7/7 | 34.757857 | 42.061847 | -7.787857 |
| FR-native-T | native-weekly | price | 77–80 | 7/7 | 39.315000 | 45.178859 | -12.513572 |
| FR-native-T | native-weekly | price | 81–84 | 7/7 | 46.031429 | 52.150360 | -11.205714 |
| FR-native-T | native-weekly | price | 85–88 | 7/7 | 38.758929 | 47.551744 | 2.563928 |
| FR-native-T | native-weekly | price | 89–92 | 7/7 | 43.461428 | 50.630445 | 6.038572 |
| FR-native-T | native-weekly | price | 93–96 | 7/7 | 50.394286 | 57.155356 | 0.442143 |
| DE_LU-hourly-T | hourly-daily | price | 1–4 | 7/7 | 23.205625 | 36.682981 | 3.520982 |
| DE_LU-hourly-T | hourly-daily | price | 5–8 | 7/7 | 24.686786 | 34.593503 | 0.947500 |
| DE_LU-hourly-T | hourly-daily | price | 9–12 | 7/7 | 33.198661 | 47.119565 | 4.290447 |
| DE_LU-hourly-T | hourly-daily | price | 13–16 | 7/7 | 36.965893 | 48.458483 | 6.011429 |
| DE_LU-hourly-T | hourly-daily | price | 17–20 | 7/7 | 32.147231 | 40.722185 | 0.092946 |
| DE_LU-hourly-T | hourly-daily | price | 21–24 | 7/7 | 22.024553 | 32.050464 | -3.857410 |
| FR-hourly-T | hourly-daily | price | 1–4 | 7/7 | 15.267321 | 19.693518 | -4.041250 |
| FR-hourly-T | hourly-daily | price | 5–8 | 7/7 | 17.456607 | 24.347667 | -7.907679 |
| FR-hourly-T | hourly-daily | price | 9–12 | 7/7 | 31.587143 | 39.895494 | -6.133214 |
| FR-hourly-T | hourly-daily | price | 13–16 | 7/7 | 23.819732 | 32.315337 | -3.229910 |
| FR-hourly-T | hourly-daily | price | 17–20 | 7/7 | 24.490982 | 30.785012 | -9.638660 |
| FR-hourly-T | hourly-daily | price | 21–24 | 7/7 | 20.366428 | 29.481351 | -5.873036 |
| DE_LU-hourly-T | hourly-weekly | price | 1–4 | 7/7 | 52.710000 | 61.415427 | 52.690178 |
| DE_LU-hourly-T | hourly-weekly | price | 5–8 | 7/7 | 53.511965 | 62.820176 | 53.511965 |
| DE_LU-hourly-T | hourly-weekly | price | 9–12 | 7/7 | 44.324197 | 53.675919 | 32.772589 |
| DE_LU-hourly-T | hourly-weekly | price | 13–16 | 7/7 | 42.584911 | 51.094819 | 35.672947 |
| DE_LU-hourly-T | hourly-weekly | price | 17–20 | 7/7 | 55.088305 | 68.974553 | 47.607591 |
| DE_LU-hourly-T | hourly-weekly | price | 21–24 | 7/7 | 40.590357 | 49.488476 | 24.832858 |
| FR-hourly-T | hourly-weekly | price | 1–4 | 7/7 | 40.735446 | 49.212575 | 19.843839 |
| FR-hourly-T | hourly-weekly | price | 5–8 | 7/7 | 40.246697 | 47.823546 | 24.377768 |
| FR-hourly-T | hourly-weekly | price | 9–12 | 7/7 | 30.611072 | 38.878262 | 12.493036 |
| FR-hourly-T | hourly-weekly | price | 13–16 | 7/7 | 21.108214 | 25.367889 | 3.137857 |
| FR-hourly-T | hourly-weekly | price | 17–20 | 7/7 | 32.555447 | 40.504200 | -10.587946 |
| FR-hourly-T | hourly-weekly | price | 21–24 | 7/7 | 44.174910 | 50.720747 | -0.540268 |
| DE_LU-native-H | chronos2 | price | 1–4 | 7/7 | 10.803653 | 20.449822 | 8.234978 |
| DE_LU-native-H | chronos2 | price | 5–8 | 7/7 | 9.741110 | 19.692003 | 9.147397 |
| DE_LU-native-H | chronos2 | price | 9–12 | 7/7 | 11.582470 | 19.758551 | 8.959633 |
| DE_LU-native-H | chronos2 | price | 13–16 | 7/7 | 15.179333 | 22.701050 | 10.008003 |
| DE_LU-native-H | chronos2 | price | 17–20 | 7/7 | 15.910411 | 22.548788 | 11.302465 |
| DE_LU-native-H | chronos2 | price | 21–24 | 7/7 | 16.975066 | 22.820583 | 10.852214 |
| DE_LU-native-H | chronos2 | price | 25–28 | 7/7 | 26.476291 | 32.880055 | 6.630479 |
| DE_LU-native-H | chronos2 | price | 29–32 | 7/7 | 28.819185 | 38.015503 | 2.512012 |
| DE_LU-native-H | chronos2 | price | 33–36 | 7/7 | 29.885338 | 42.582567 | 2.076789 |
| DE_LU-native-H | chronos2 | price | 37–40 | 7/7 | 30.355758 | 43.513153 | 3.456575 |
| DE_LU-native-H | chronos2 | price | 41–44 | 7/7 | 32.016818 | 44.470809 | 6.468469 |
| DE_LU-native-H | chronos2 | price | 45–48 | 7/7 | 36.230575 | 50.429816 | 10.081116 |
| DE_LU-native-H | chronos2 | price | 49–52 | 7/7 | 34.382381 | 50.194769 | 9.232885 |
| DE_LU-native-H | chronos2 | price | 53–56 | 7/7 | 33.338771 | 49.474412 | 9.018069 |
| DE_LU-native-H | chronos2 | price | 57–60 | 7/7 | 33.387226 | 46.002030 | 5.943124 |
| DE_LU-native-H | chronos2 | price | 61–64 | 7/7 | 33.749528 | 44.695084 | 2.818068 |
| DE_LU-native-H | chronos2 | price | 65–68 | 7/7 | 35.620103 | 41.127140 | 7.151745 |
| DE_LU-native-H | chronos2 | price | 69–72 | 7/7 | 32.497859 | 35.771028 | 9.848102 |
| DE_LU-native-H | chronos2 | price | 73–76 | 7/7 | 29.193555 | 37.040340 | 3.934694 |
| DE_LU-native-H | chronos2 | price | 77–80 | 7/7 | 21.319932 | 32.956350 | -3.285065 |
| DE_LU-native-H | chronos2 | price | 81–84 | 7/7 | 20.883483 | 32.292825 | -2.272712 |
| DE_LU-native-H | chronos2 | price | 85–88 | 7/7 | 23.106260 | 31.844505 | 2.614046 |
| DE_LU-native-H | chronos2 | price | 89–92 | 7/7 | 23.134181 | 32.510728 | 0.171951 |
| DE_LU-native-H | chronos2 | price | 93–96 | 7/7 | 22.026575 | 31.194875 | -2.762289 |
| DE_LU-native-F | chronos2 | price | 1–4 | 7/7 | 12.164340 | 21.972559 | 9.413681 |
| DE_LU-native-F | chronos2 | price | 5–8 | 7/7 | 12.248403 | 22.797719 | 11.367071 |
| DE_LU-native-F | chronos2 | price | 9–12 | 7/7 | 15.194647 | 24.886959 | 12.232145 |
| DE_LU-native-F | chronos2 | price | 13–16 | 7/7 | 19.805279 | 29.067898 | 14.147858 |
| DE_LU-native-F | chronos2 | price | 17–20 | 7/7 | 21.433651 | 30.720494 | 17.321226 |
| DE_LU-native-F | chronos2 | price | 21–24 | 7/7 | 21.182325 | 28.816190 | 16.616490 |
| DE_LU-native-F | chronos2 | price | 25–28 | 7/7 | 27.311581 | 33.430218 | 10.122907 |
| DE_LU-native-F | chronos2 | price | 29–32 | 7/7 | 29.391987 | 35.596937 | 4.948094 |
| DE_LU-native-F | chronos2 | price | 33–36 | 7/7 | 29.756530 | 40.193230 | 4.808765 |
| DE_LU-native-F | chronos2 | price | 37–40 | 7/7 | 30.559846 | 40.848825 | 5.765742 |
| DE_LU-native-F | chronos2 | price | 41–44 | 7/7 | 33.226438 | 42.053981 | 8.910730 |
| DE_LU-native-F | chronos2 | price | 45–48 | 7/7 | 37.699881 | 47.267489 | 12.149958 |
| DE_LU-native-F | chronos2 | price | 49–52 | 7/7 | 35.041231 | 46.757594 | 12.029734 |
| DE_LU-native-F | chronos2 | price | 53–56 | 7/7 | 34.857600 | 46.214117 | 11.419821 |
| DE_LU-native-F | chronos2 | price | 57–60 | 7/7 | 34.822647 | 43.951743 | 8.076890 |
| DE_LU-native-F | chronos2 | price | 61–64 | 7/7 | 36.270517 | 44.000243 | 5.781614 |
| DE_LU-native-F | chronos2 | price | 65–68 | 7/7 | 36.986764 | 39.986610 | 10.209468 |
| DE_LU-native-F | chronos2 | price | 69–72 | 7/7 | 33.335223 | 36.555017 | 12.762142 |
| DE_LU-native-F | chronos2 | price | 73–76 | 7/7 | 28.823268 | 34.593567 | 6.812422 |
| DE_LU-native-F | chronos2 | price | 77–80 | 7/7 | 22.437763 | 28.449793 | -0.942895 |
| DE_LU-native-F | chronos2 | price | 81–84 | 7/7 | 22.637858 | 28.877588 | 0.067339 |
| DE_LU-native-F | chronos2 | price | 85–88 | 7/7 | 25.643738 | 29.579272 | 4.748539 |
| DE_LU-native-F | chronos2 | price | 89–92 | 7/7 | 27.072183 | 31.054966 | 2.055048 |
| DE_LU-native-F | chronos2 | price | 93–96 | 7/7 | 25.658772 | 31.377892 | 0.907530 |
| DE_LU-hourly-H | chronos2 | price | 1–4 | 7/7 | 16.498824 | 22.910957 | 7.485776 |
| DE_LU-hourly-H | chronos2 | price | 5–8 | 7/7 | 24.893529 | 31.315818 | 7.040002 |
| DE_LU-hourly-H | chronos2 | price | 9–12 | 7/7 | 30.807104 | 44.351141 | 2.940507 |
| DE_LU-hourly-H | chronos2 | price | 13–16 | 7/7 | 32.998296 | 44.917296 | 4.854390 |
| DE_LU-hourly-H | chronos2 | price | 17–20 | 7/7 | 29.274576 | 38.404653 | 1.875391 |
| DE_LU-hourly-H | chronos2 | price | 21–24 | 7/7 | 22.362915 | 32.315858 | -3.249716 |
| DE_LU-hourly-F | chronos2 | price | 1–4 | 7/7 | 18.109216 | 24.468585 | 7.305040 |
| DE_LU-hourly-F | chronos2 | price | 5–8 | 7/7 | 26.783167 | 32.087860 | 8.873020 |
| DE_LU-hourly-F | chronos2 | price | 9–12 | 7/7 | 31.740536 | 42.016087 | 5.458137 |
| DE_LU-hourly-F | chronos2 | price | 13–16 | 7/7 | 35.360967 | 42.673400 | 8.728874 |
| DE_LU-hourly-F | chronos2 | price | 17–20 | 7/7 | 32.017720 | 35.914850 | 10.583836 |
| DE_LU-hourly-F | chronos2 | price | 21–24 | 7/7 | 26.463175 | 30.667317 | 4.967861 |
| FR-native-H | chronos2 | price | 1–4 | 7/7 | 9.550163 | 15.761381 | 3.548255 |
| FR-native-H | chronos2 | price | 5–8 | 7/7 | 9.297990 | 13.047491 | 3.322153 |
| FR-native-H | chronos2 | price | 9–12 | 7/7 | 11.789883 | 16.671523 | 2.579732 |
| FR-native-H | chronos2 | price | 13–16 | 7/7 | 13.680872 | 19.449269 | 4.483656 |
| FR-native-H | chronos2 | price | 17–20 | 7/7 | 11.396185 | 17.864471 | 5.359726 |
| FR-native-H | chronos2 | price | 21–24 | 7/7 | 9.338897 | 17.182869 | 4.766511 |
| FR-native-H | chronos2 | price | 25–28 | 7/7 | 13.848297 | 22.067290 | 7.231676 |
| FR-native-H | chronos2 | price | 29–32 | 7/7 | 25.718806 | 33.063053 | 4.288979 |
| FR-native-H | chronos2 | price | 33–36 | 7/7 | 30.718931 | 35.934746 | 1.584704 |
| FR-native-H | chronos2 | price | 37–40 | 7/7 | 27.914037 | 32.596677 | 1.814395 |
| FR-native-H | chronos2 | price | 41–44 | 7/7 | 25.342134 | 30.468180 | 2.116807 |
| FR-native-H | chronos2 | price | 45–48 | 7/7 | 20.619248 | 25.478150 | 6.590574 |
| FR-native-H | chronos2 | price | 49–52 | 7/7 | 18.079953 | 23.824206 | 4.793338 |
| FR-native-H | chronos2 | price | 53–56 | 7/7 | 17.252787 | 23.298432 | 5.538490 |
| FR-native-H | chronos2 | price | 57–60 | 7/7 | 16.917072 | 24.115468 | 3.404083 |
| FR-native-H | chronos2 | price | 61–64 | 7/7 | 22.883268 | 28.589116 | -1.352145 |
| FR-native-H | chronos2 | price | 65–68 | 7/7 | 20.502680 | 24.817916 | -3.310281 |
| FR-native-H | chronos2 | price | 69–72 | 7/7 | 15.937888 | 21.814387 | -7.197943 |
| FR-native-H | chronos2 | price | 73–76 | 7/7 | 23.214455 | 29.614880 | -11.502134 |
| FR-native-H | chronos2 | price | 77–80 | 7/7 | 19.849432 | 27.901095 | -8.659581 |
| FR-native-H | chronos2 | price | 81–84 | 7/7 | 25.892863 | 32.469876 | -10.991303 |
| FR-native-H | chronos2 | price | 85–88 | 7/7 | 27.389460 | 33.862495 | -4.705658 |
| FR-native-H | chronos2 | price | 89–92 | 7/7 | 25.957247 | 34.687320 | -2.924444 |
| FR-native-H | chronos2 | price | 93–96 | 7/7 | 28.004904 | 38.494351 | -3.206180 |
| FR-native-F | chronos2 | price | 1–4 | 7/7 | 8.876254 | 15.785543 | 3.489141 |
| FR-native-F | chronos2 | price | 5–8 | 7/7 | 8.394400 | 12.247382 | 2.813592 |
| FR-native-F | chronos2 | price | 9–12 | 7/7 | 11.451397 | 16.183210 | 2.076294 |
| FR-native-F | chronos2 | price | 13–16 | 7/7 | 13.996926 | 19.319290 | 4.114430 |
| FR-native-F | chronos2 | price | 17–20 | 7/7 | 12.447734 | 17.891510 | 4.565297 |
| FR-native-F | chronos2 | price | 21–24 | 7/7 | 10.500619 | 16.852365 | 4.067234 |
| FR-native-F | chronos2 | price | 25–28 | 7/7 | 15.531743 | 22.022282 | 7.963023 |
| FR-native-F | chronos2 | price | 29–32 | 7/7 | 26.940089 | 33.309326 | 6.113320 |
| FR-native-F | chronos2 | price | 33–36 | 7/7 | 31.725614 | 36.722612 | 4.237369 |
| FR-native-F | chronos2 | price | 37–40 | 7/7 | 29.033897 | 33.254371 | 4.172102 |
| FR-native-F | chronos2 | price | 41–44 | 7/7 | 26.545153 | 30.804744 | 4.025923 |
| FR-native-F | chronos2 | price | 45–48 | 7/7 | 22.261803 | 25.569138 | 8.252086 |
| FR-native-F | chronos2 | price | 49–52 | 7/7 | 19.764456 | 23.317531 | 7.573457 |
| FR-native-F | chronos2 | price | 53–56 | 7/7 | 17.752369 | 22.509618 | 7.972478 |
| FR-native-F | chronos2 | price | 57–60 | 7/7 | 16.820588 | 23.062475 | 5.851185 |
| FR-native-F | chronos2 | price | 61–64 | 7/7 | 21.679314 | 27.068485 | 1.130866 |
| FR-native-F | chronos2 | price | 65–68 | 7/7 | 18.863057 | 23.387876 | 0.841832 |
| FR-native-F | chronos2 | price | 69–72 | 7/7 | 15.263411 | 21.086199 | -2.340741 |
| FR-native-F | chronos2 | price | 73–76 | 7/7 | 20.860434 | 26.672119 | -6.480553 |
| FR-native-F | chronos2 | price | 77–80 | 7/7 | 16.084326 | 21.872311 | -3.531261 |
| FR-native-F | chronos2 | price | 81–84 | 7/7 | 23.383523 | 27.930525 | -4.876483 |
| FR-native-F | chronos2 | price | 85–88 | 7/7 | 25.202005 | 29.611119 | 1.065313 |
| FR-native-F | chronos2 | price | 89–92 | 7/7 | 23.815967 | 29.647479 | 2.251182 |
| FR-native-F | chronos2 | price | 93–96 | 7/7 | 25.958619 | 32.581335 | 2.872892 |
| FR-hourly-H | chronos2 | price | 1–4 | 7/7 | 10.986216 | 15.654454 | 4.059483 |
| FR-hourly-H | chronos2 | price | 5–8 | 7/7 | 16.131590 | 23.330840 | 7.485274 |
| FR-hourly-H | chronos2 | price | 9–12 | 7/7 | 28.585247 | 33.873890 | 5.033211 |
| FR-hourly-H | chronos2 | price | 13–16 | 7/7 | 20.902483 | 25.183134 | 4.209647 |
| FR-hourly-H | chronos2 | price | 17–20 | 7/7 | 21.463128 | 27.226558 | -9.330507 |
| FR-hourly-H | chronos2 | price | 21–24 | 7/7 | 26.409548 | 32.372349 | -6.824342 |
| FR-hourly-F | chronos2 | price | 1–4 | 7/7 | 10.004745 | 13.781620 | 1.265213 |
| FR-hourly-F | chronos2 | price | 5–8 | 7/7 | 16.874183 | 22.709806 | 4.586952 |
| FR-hourly-F | chronos2 | price | 9–12 | 7/7 | 29.257270 | 34.071734 | 2.717112 |
| FR-hourly-F | chronos2 | price | 13–16 | 7/7 | 19.146484 | 22.084374 | 2.660085 |
| FR-hourly-F | chronos2 | price | 17–20 | 7/7 | 19.290006 | 24.232953 | -8.700153 |
| FR-hourly-F | chronos2 | price | 21–24 | 7/7 | 24.117905 | 29.267692 | -7.210296 |

## Failures

None.

## Scope and replay

Probabilistic availability and native forecast semantics are saved in report.json. A point-only forecast leaves quantile metrics explicitly not applicable; baseline quantiles may be synthetic.

Replay recomputes legal windows from retained source CSVs, verifies the frozen plan and durable events, and scores the committed predictions without loading a model. report.json contains record IDs, full paired results and metric status counts.

Scalar counts are not independent sample sizes. No significance claim is made; repeated inference is not an additional statistical sample.

- Physical 24h horizon is not a full 25h local delivery day on the DST transition.
- No load/wind/PV forecast covariates without historical publication-vintage evidence.
- One month and seven paired origins per zone do not establish statistical significance or generality.
- Latest revised historical prices are not a proven auction-time backtest; pretraining overlap is unknown.
