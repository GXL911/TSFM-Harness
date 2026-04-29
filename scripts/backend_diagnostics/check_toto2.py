"""Diagnostic script for the Toto2 backend.

This script is not part of the public API. Run it inside the dedicated
`zero-toto2` environment before enabling the Toto2 baseline.
"""

from __future__ import annotations

import sys
import time

import numpy as np
import torch
from toto2 import Toto2Model


MODEL_ID = "Datadog/Toto-2.0-4m"


def main() -> None:
    print("python:", sys.version)
    print("torch:", torch.__version__)
    print("cuda_available:", torch.cuda.is_available())

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("device:", device)

    if torch.cuda.is_available():
        print("cuda_device:", torch.cuda.get_device_name(0))

    print("loading:", MODEL_ID)
    model = Toto2Model.from_pretrained(MODEL_ID, map_location=device)
    model = model.to(device).eval()

    t_len = 256
    feature_count = 6
    horizon = 48

    rng = np.random.default_rng(42)
    X = rng.normal(size=(t_len, feature_count)).astype("float32")

    target = torch.as_tensor(X.T, dtype=torch.float32, device=device).unsqueeze(0)
    target_mask = torch.ones_like(target, dtype=torch.bool)
    series_ids = torch.zeros((1, feature_count), dtype=torch.long, device=device)

    print("target shape:", tuple(target.shape))
    print("target_mask shape:", tuple(target_mask.shape))
    print("series_ids shape:", tuple(series_ids.shape))

    start = time.time()

    with torch.no_grad():
        quantiles = model.forecast(
            {
                "target": target,
                "target_mask": target_mask,
                "series_ids": series_ids,
            },
            horizon=horizon,
            decode_block_size=None,
            has_missing_values=False,
        )

    elapsed = time.time() - start

    print("output type:", type(quantiles))
    print("output shape:", tuple(quantiles.shape))
    print("elapsed_sec:", round(elapsed, 3))

    knots = getattr(getattr(model, "output_head", None), "knots", None)
    print("output_head.knots:", knots)

    expected = (9, 1, feature_count, horizon)
    if tuple(quantiles.shape) != expected:
        raise RuntimeError(f"Expected output shape {expected}, got {tuple(quantiles.shape)}.")

    arr = quantiles.detach().cpu().float().numpy()

    if not np.isfinite(arr).all():
        raise RuntimeError("Toto2 output contains NaN or Inf.")

    print("q10 sample:", arr[0, 0, 0, :5])
    print("q50 sample:", arr[4, 0, 0, :5])
    print("q90 sample:", arr[8, 0, 0, :5])
    print("Toto2 diagnostic passed.")


if __name__ == "__main__":
    main()
