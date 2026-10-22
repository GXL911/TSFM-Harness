"""Bounded synthetic official-API differential; no accuracy claim or outcome selection."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from tsfm_lab._internal.artifact_io import write_json, write_manifest
from tsfm_lab._internal.canonical import fingerprint_json
from tsfm_lab.adapters.timesfm3_native import TimesFM3NativeForecaster, PREDICT_OPTIONS
from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.codec import forecast_request_to_dict
from tsfm_lab.study.provenance import repository_provenance
from tsfm_lab.tasks.origin import ForecastOrigin


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("differential requires a new directory")
    args.output.mkdir(parents=True)
    import torch

    torch.set_num_threads(2)
    x = np.arange(168, dtype=np.float32)
    columns = {
        "target_a": np.sin(x / 12) + x / 80,
        "target_b": np.cos(x / 16) - x / 100,
        "observed": np.sin(x / 7),
        "calendar": np.sin(x * 2 * np.pi / 24),
    }
    requests = {}
    for case, rich in (("target_only", False), ("rich_masked", True)):
        history = pd.DataFrame(columns if rich else {"target_a": columns["target_a"]})
        available = pd.DataFrame(True, index=history.index, columns=history.columns)
        if rich:
            available.loc[160:167, "observed"] = False
            history.loc[160:167, "observed"] = 1e9
        future = pd.DataFrame(
            {"calendar": np.sin(np.arange(168, 192) * 2 * np.pi / 24)} if rich else {},
            index=range(24),
        )
        requests[case] = ForecastRequest(
            task_fingerprint=fingerprint_json(
                {"kind": "synthetic-official-differential-v1", "case": case}
            ),
            origin=ForecastOrigin(target_start_index=168),
            series_key=(),
            horizon=24,
            quantiles=(0.1, 0.5, 0.9),
            frequency="h",
            target_columns=("target_a", "target_b") if rich else ("target_a",),
            past_covariates=("observed",) if rich else (),
            future_covariates=("calendar",) if rich else (),
            static_feature_names=(),
            static_features={},
            history=history,
            history_available=available,
            future_known=future,
        )
    write_json(
        args.output / "plan.json",
        {
            "schema_version": 1,
            "scope": "synthetic official differential only",
            "requests": {k: forecast_request_to_dict(v) for k, v in requests.items()},
        },
    )
    write_json(args.output / "run.json", repository_provenance())
    results = []
    with TimesFM3NativeForecaster() as adapter:
        for case, request in requests.items():
            actual = adapter.forecast_request(request)
            # Independent hand assembly, not the adapter's payload or converter.
            legal = request.history.where(request.history_available, np.nan)
            context = np.stack(
                [legal[name].to_numpy(dtype=np.float32) for name in request.target_columns]
            )
            po = (
                np.stack(
                    [legal[name].to_numpy(dtype=np.float32) for name in request.past_covariates]
                )
                if request.past_covariates
                else None
            )
            pf = (
                np.stack(
                    [
                        np.r_[
                            legal[name].to_numpy(dtype=np.float32),
                            request.future_known[name].to_numpy(dtype=np.float32),
                        ]
                        for name in request.future_covariates
                    ]
                )
                if request.future_covariates
                else None
            )
            direct = adapter._forecaster.predict(
                context=context,
                horizon=24,
                past_only_covariates=po,
                past_future_covariates=pf,
                return_quantiles=True,
                **PREDICT_OPTIONS,
            )
            expected_point = direct.forecast.T.copy()
            expected_quantiles = np.stack([direct.quantiles[:, :, i].T for i in (0, 4, 8)])
            np.testing.assert_array_equal(actual.point, expected_point)
            np.testing.assert_array_equal(actual.quantiles, expected_quantiles)
            (args.output / f"{case}.forecast.json").write_bytes(
                forecast_result_artifact_bytes(actual)
            )
            write_json(
                args.output / f"{case}.official.json",
                {
                    "point": expected_point.tolist(),
                    "quantiles": expected_quantiles.tolist(),
                    "quantile_levels": [0.1, 0.5, 0.9],
                },
            )
            results.append(
                {
                    "case": case,
                    "target_count": len(request.target_columns),
                    "horizon": 24,
                    "point_equal": True,
                    "quantiles_equal": True,
                    "max_abs_difference": 0.0,
                }
            )
    write_json(
        args.output / "summary.json",
        {
            "schema_version": 1,
            "cases": results,
            "scope": "same pinned model instance; independently assembled official input/output arrays; no accuracy metrics",
        },
    )
    write_manifest(args.output)
    print(results, flush=True)


if __name__ == "__main__":
    main()
