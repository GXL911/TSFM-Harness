"""Evaluation-only sequence splitting utilities.

The public model contract accepts an already-separated context ``X[L, F]``.
This module owns the distinct holdout invariant ``N > H`` for a complete
sequence of total length ``N``.
"""

from __future__ import annotations

import numpy as np

from tsfm_lab.core.validation import validate_pred_len


def split_single_holdout(
    full_series: np.ndarray,
    pred_len: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Split ``full_series[N, F]`` into context ``[N-H, F]`` and target ``[H, F]``."""

    values = np.asarray(full_series, dtype=np.float32)

    if values.ndim != 2:
        raise ValueError(f"full_series must have shape [N, F], got {values.shape}.")

    if values.shape[1] < 1:
        raise ValueError("full_series must contain at least one feature.")

    if not np.isfinite(values).all():
        raise ValueError("full_series contains NaN or Inf.")

    horizon = validate_pred_len(pred_len)
    total_length = values.shape[0]

    if total_length <= horizon:
        raise ValueError(
            "A holdout split requires total_length > pred_len, got "
            f"N={total_length}, pred_len={horizon}."
        )

    context = np.ascontiguousarray(values[:-horizon])
    target = np.ascontiguousarray(values[-horizon:])
    return context, target
