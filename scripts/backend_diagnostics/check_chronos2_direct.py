"""Chronos2 direct/covariate API diagnostic.

This script checks future adapter candidates. It does not register a
TSFM-Harness backend and does not update reference benchmark results.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


MODEL_ID = "amazon/chronos-2"
T = 96
F = 3
H = 24
QUANTILES = [0.1, 0.5, 0.9]
OUT_PATH = Path("results/runs/chronos2_direct_diagnostic_report.json")


def make_X(seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(T, dtype=np.float32)
    base = np.sin(t / 12.0)
    return np.stack(
        [base + 0.1 * j + 0.05 * rng.normal(size=T) for j in range(F)],
        axis=1,
    ).astype("float32")


def make_context_df(X: np.ndarray) -> pd.DataFrame:
    timestamps = pd.date_range("2025-01-01", periods=T, freq="h")
    return pd.DataFrame(
        {
            "id": ["series_0"] * T,
            "timestamp": timestamps,
            "y0": X[:, 0],
            "y1": X[:, 1],
            "y2": X[:, 2],
            "known_cov": np.cos(np.arange(T) / 24.0).astype("float32"),
            "past_cov": np.random.default_rng(123).normal(size=T).astype("float32"),
        }
    )


def make_future_df(context_df: pd.DataFrame) -> pd.DataFrame:
    start = context_df["timestamp"].max() + pd.Timedelta(hours=1)
    timestamps = pd.date_range(start, periods=H, freq="h")
    return pd.DataFrame(
        {
            "id": ["series_0"] * H,
            "timestamp": timestamps,
            "known_cov": np.cos(np.arange(H) / 24.0).astype("float32"),
        }
    )


def summarize_pred_df(pred_df: pd.DataFrame) -> dict[str, Any]:
    return {
        "shape": list(pred_df.shape),
        "columns": [str(c) for c in pred_df.columns],
        "has_predictions": "predictions" in pred_df.columns,
        "has_target_name": "target_name" in pred_df.columns,
        "has_quantile_columns": all(str(q) in pred_df.columns for q in QUANTILES),
        "target_name_counts": (
            pred_df["target_name"].value_counts().to_dict()
            if "target_name" in pred_df.columns
            else {}
        ),
        "head": pred_df.head(3).to_dict(orient="records"),
    }


def run_tensor_multivariate_case(pipeline: Any, X: np.ndarray) -> dict[str, Any]:
    try:
        quantiles, mean = pipeline.predict_quantiles(
            inputs=[X.T],
            prediction_length=H,
            quantile_levels=QUANTILES,
            batch_size=256,
        )

        q0 = quantiles[0]
        m0 = mean[0]

        q_shape = list(q0.shape)
        m_shape = list(m0.shape)

        convertible = q_shape == [F, H, len(QUANTILES)] and m_shape == [F, H]

        return {
            "status": "passed",
            "quantiles_shape": q_shape,
            "mean_shape": m_shape,
            "expected_quantiles_shape": [F, H, len(QUANTILES)],
            "expected_mean_shape": [F, H],
            "forecast_result_convertible": convertible,
        }
    except Exception as exc:
        return {
            "status": "failed",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }


def run_predict_df_case(
    pipeline: Any,
    *,
    df: pd.DataFrame,
    future_df: pd.DataFrame | None,
    target: str | list[str],
) -> dict[str, Any]:
    try:
        pred_df = pipeline.predict_df(
            df=df,
            future_df=future_df,
            prediction_length=H,
            quantile_levels=QUANTILES,
            id_column="id",
            timestamp_column="timestamp",
            target=target,
        )
        summary = summarize_pred_df(pred_df)

        expected_targets = target if isinstance(target, list) else [target]
        expected_counts = {t: H for t in expected_targets}
        counts = summary["target_name_counts"]

        summary["expected_target_name_counts"] = expected_counts
        summary["target_name_counts_match"] = all(counts.get(t) == H for t in expected_targets)

        return {"status": "passed", **summary}
    except Exception as exc:
        return {
            "status": "failed",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }


def main() -> None:
    from chronos import Chronos2Pipeline

    print(f"Loading {MODEL_ID}...")
    pipeline = Chronos2Pipeline.from_pretrained(MODEL_ID, device_map="cpu")

    X = make_X()
    context_df = make_context_df(X)
    future_df = make_future_df(context_df)

    report: dict[str, Any] = {
        "model_id": MODEL_ID,
        "T": T,
        "F": F,
        "H": H,
        "quantiles": QUANTILES,
        "cases": {},
    }

    report["cases"]["tensor_multivariate"] = run_tensor_multivariate_case(pipeline, X)

    report["cases"]["df_single_target"] = run_predict_df_case(
        pipeline=pipeline,
        df=context_df[["id", "timestamp", "y0"]],
        future_df=None,
        target="y0",
    )

    report["cases"]["df_multi_target"] = run_predict_df_case(
        pipeline=pipeline,
        df=context_df[["id", "timestamp", "y0", "y1", "y2"]],
        future_df=None,
        target=["y0", "y1", "y2"],
    )

    report["cases"]["df_single_target_future_covariate"] = run_predict_df_case(
        pipeline=pipeline,
        df=context_df[["id", "timestamp", "y0", "known_cov"]],
        future_df=future_df,
        target="y0",
    )

    report["cases"]["df_multi_target_future_covariate"] = run_predict_df_case(
        pipeline=pipeline,
        df=context_df[["id", "timestamp", "y0", "y1", "y2", "known_cov"]],
        future_df=future_df,
        target=["y0", "y1", "y2"],
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    print(json.dumps(report, indent=2, default=str))
    print(f"Wrote report to {OUT_PATH}")


if __name__ == "__main__":
    main()
