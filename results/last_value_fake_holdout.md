# Last Value Fake Holdout

## Status

Validated non-trained persistence baseline for the fake holdout benchmark.

## Model

```text
model_name = last_value
backend = Non-trained classical baseline
environment = core
model_id = baseline/last_value
input_layout = joint_matrix
cross_feature_semantics = rule_independent
uncertainty_source = empirical_residual_quantiles
uses_future_covariates = False
training_mode = non_trained_rule
point_kind = last_observation
```

## Results

```text
mae: 1.360934
rmse: 1.720802
mean_pinball_loss: 0.495316
coverage_80: 0.427083
width_80: 1.882459
```

## Notes

The point forecast repeats the latest observed row for every horizon. Quantiles
are point forecasts plus empirical one-step residual quantiles computed per
feature on the context window.
