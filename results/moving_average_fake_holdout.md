# Moving Average Fake Holdout

## Status

Validated non-trained smoothing baseline for the fake holdout benchmark.

## Model

```text
model_name = moving_average
backend = Non-trained classical baseline
environment = core
model_id = baseline/moving_average_w24
input_layout = joint_matrix
cross_feature_semantics = rule_independent
uncertainty_source = empirical_residual_quantiles
uses_future_covariates = False
training_mode = non_trained_rule
point_kind = rolling_window_mean
```

## Results

```text
mae: 0.894497
rmse: 1.106897
mean_pinball_loss: 0.263451
coverage_80: 0.798611
width_80: 2.675463
```

## Notes

The point forecast repeats the latest rolling mean with `window=24`. Quantiles
are point forecasts plus empirical rolling-window residual quantiles computed
per feature on the context window.
