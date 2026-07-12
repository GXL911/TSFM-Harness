# Seasonal Naive Fake Holdout

## Status

Validated non-trained seasonality baseline for the fake holdout benchmark.

## Model

```text
model_name = seasonal_naive
backend = Non-trained classical baseline
environment = core
model_id = baseline/seasonal_naive_p24
input_layout = joint_matrix
cross_feature_semantics = rule_independent
uncertainty_source = empirical_residual_quantiles
uses_future_covariates = False
training_mode = non_trained_rule
point_kind = seasonal_lag_observation
```

## Results

```text
mae: 0.597398
rmse: 0.748188
mean_pinball_loss: 0.188470
coverage_80: 0.777778
width_80: 1.849534
```

## Notes

The point forecast repeats the latest observed seasonal cycle with
`seasonal_period=24`. Quantiles are point forecasts plus empirical seasonal
residual quantiles computed per feature on the context window.
