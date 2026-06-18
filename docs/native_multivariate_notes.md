# Native Multivariate Notes

## Why This Document Exists

TSFM-Harness now supports two adapter input modes:

- `feature_as_item_univariate`
- `native_multivariate`

The fake holdout summary includes both modes, so metrics should not be read as a
pure model-quality leaderboard. Non-trained baseline controls also preserve the
full `X[T,F]` shape, but they are rule controls rather than learned native
multivariate backends.

## Current Backend Modes

| Backend | Adapter input mode | Meaning |
|---|---|---|
| `chronos2` | `feature_as_item_univariate` | each column is one independent univariate series |
| `chronos2_direct` | `native_multivariate` | the whole `X[T,F]` matrix is one Chronos2 direct multivariate task |
| `timesfm` | `feature_as_item_univariate` | each column is one independent univariate series |
| `moirai2` | `feature_as_item_univariate` | each column is one independent univariate series |
| `toto2` | `native_multivariate` | the whole `X[T,F]` matrix is one multivariate sequence |

## Feature-As-Item Mode

```text
X[:,0] -> series_0
X[:,1] -> series_1
...
X[:,F-1] -> series_F
```

This mode is useful for adapting univariate or panel-style APIs to the shared
`ForecastResult` contract.

## Native Multivariate Mode

```text
X[T,F] -> target[1,F,T]
```

This mode preserves cross-feature structure inside one model input tensor.

Historically, `toto2` was the first backend using this mode. In v0.6.3, native
multivariate adapter routes include:

- `toto2`
- `chronos2_direct`

Both preserve `X[T,F]` as a multivariate input, but their model APIs differ:

- Toto2 uses `target[1,F,T]`.
- Chronos2 direct uses `inputs=[X.T.copy()]`.

## Interpretation Policy

The fake holdout benchmark is useful for checking:

- adapter execution;
- shape conversion;
- quantile conversion;
- result metadata;
- reference-result reproducibility.

It should not be used as evidence that one model family is generally better than
another.

## Future Work

Planned future variants:

- `chronos2_direct_covariate`: target/covariate-informed adapter;
- possible point-only backends after a point-forecast contract extension.
