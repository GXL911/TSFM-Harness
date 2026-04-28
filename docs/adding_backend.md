# Adding a New Backend

## Step 1: Choose Adapter Input Mode

| Mode | Meaning |
|---|---|
| `feature_as_item_univariate` | Each feature column becomes one independent univariate series. |
| `native_multivariate` | The whole `X[T,F]` matrix is passed as one multivariate series. |
| `target_with_covariates` | Target columns and covariate columns are separated. |
| `api_multiseries` | External API backend accepting multiple series. |
| `point_only_feature_as_item` | Backend outputs point forecasts only. |

## Step 2: Write an Adapter Plan

Create:

```text
docs/adapters/<backend>_adapter_plan.md
```

The plan must answer:

- installation route;
- environment name;
- input format;
- output format;
- quantile or sample support;
- native multivariate support;
- covariate support;
- mapping to `ForecastResult`.

## Step 3: Write an API Spike

Create:

```text
scripts/spikes/check_<backend>.py
```

The spike must answer:

- can imports work?
- can weights load?
- what is input shape?
- what is output shape?
- are quantiles/samples available?
- can output become `[Q,H,F]`?

## Step 4: Implement Converter Tests First

Do not download real models in unit tests.

## Step 5: Implement Adapter

Adapter must return `ForecastResult`.

Use `make_adapter_metadata(...)` to record core metadata fields.

## Step 6: Register Backend

Update:

```text
src/tsfm_lab/core/registry.py
```

## Step 7: Run Fake Holdout

```bash
python scripts/run_fake_holdout.py --model <backend> --T 600 --F 6 --H 48 --seed 42
```

## Step 8: Update Reference Registry

Edit:

```text
results/fake_holdout_reference.json
```

Then run:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
```

## Step 9: Update Docs

Update:

```text
docs/envs.md
docs/model_capability_matrix.md
README.md
```
