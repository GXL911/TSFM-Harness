import numpy as np
import pandas as pd


def coerce_X_and_feature_names(X, feature_names=None) -> tuple[np.ndarray, list[str]]:
    """
    Convert input into a float32 array and recover feature names.

    Expected shape:
        [T, F]
    """
    if isinstance(X, pd.DataFrame):
        inferred_feature_names = [str(c) for c in X.columns]
        X_arr = X.to_numpy(dtype=np.float32)
    else:
        inferred_feature_names = None
        X_arr = np.asarray(X, dtype=np.float32)

    validate_X_array(X_arr)

    if feature_names is None:
        if inferred_feature_names is not None:
            feature_names = inferred_feature_names
        else:
            feature_names = [f"feature_{j}" for j in range(X_arr.shape[1])]
    else:
        feature_names = [str(name) for name in feature_names]

    if len(feature_names) != X_arr.shape[1]:
        raise ValueError(
            f"len(feature_names)={len(feature_names)} must match F={X_arr.shape[1]}."
        )

    return X_arr, feature_names


def validate_X_array(X: np.ndarray) -> None:
    """Validate a numeric array with shape [T, F]."""

    if X.ndim != 2:
        raise ValueError(f"X must have shape [T, F], got {X.shape}.")

    if X.shape[0] < 2:
        raise ValueError(f"X must contain at least 2 timesteps, got T={X.shape[0]}.")

    if X.shape[1] < 1:
        raise ValueError(f"X must contain at least 1 feature, got F={X.shape[1]}.")

    if not np.isfinite(X).all():
        raise ValueError("X contains NaN or Inf. Please clean the input first.")


def validate_X(X) -> np.ndarray:
    """
    Validate and convert input X to float32 NumPy array.

    Expected shape:
        [T, F]
    """
    X_arr, _ = coerce_X_and_feature_names(X)
    return X_arr


def validate_quantiles(quantiles) -> list[float]:
    """Normalize quantile levels into a sorted unique list in the open interval (0, 1)."""

    qs = sorted(float(q) for q in quantiles)

    if len(qs) == 0:
        raise ValueError("quantiles must not be empty.")

    if len(set(qs)) != len(qs):
        raise ValueError(f"quantiles must be unique, got {qs}.")

    if not all(0.0 < q < 1.0 for q in qs):
        raise ValueError(f"All quantiles must be in (0, 1), got {qs}.")

    return qs


def validate_pred_len(pred_len: int, T: int) -> int:
    """Validate a positive forecast horizon that leaves at least one context row."""

    if isinstance(pred_len, bool):
        raise ValueError("pred_len must be a positive integer, not bool.")

    if int(pred_len) != pred_len:
        raise ValueError(f"pred_len must be an integer, got {pred_len!r}.")

    pred_len = int(pred_len)

    if pred_len <= 0:
        raise ValueError(f"pred_len must be positive, got {pred_len}.")

    if T <= pred_len:
        raise ValueError(f"Need T > pred_len, got T={T}, pred_len={pred_len}.")

    return pred_len
