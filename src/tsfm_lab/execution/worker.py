from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.execution.adapter import execute_forecast_request
from tsfm_lab.runtime.codec import forecast_request_fingerprint, forecast_request_from_dict
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy


def _harness_version() -> str:
    try:
        return importlib_metadata.version("tsfm-harness")
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


def _model_route_from_dict(raw: dict[str, Any]) -> ModelRoute:
    if not isinstance(raw, dict):
        raise TypeError("model_route must be a JSON object.")
    adapter_kwargs = raw.get("adapter_kwargs", {})
    if not isinstance(adapter_kwargs, dict):
        raise TypeError("model_route.adapter_kwargs must be a JSON object.")
    return ModelRoute.from_dict(
        str(raw["model_name"]),
        model_id=raw.get("model_id"),
        adapter_kwargs=adapter_kwargs,
    )


def _runtime_policy_from_dict(raw: dict[str, Any]) -> RuntimePolicy:
    if not isinstance(raw, dict):
        raise TypeError("runtime_policy must be a JSON object.")
    settings = raw.get("settings", {})
    if not isinstance(settings, dict):
        raise TypeError("runtime_policy.settings must be a JSON object.")
    return RuntimePolicy.from_dict(
        str(raw.get("policy_name", "default")),
        settings=settings,
    )


def execute_envelope(raw: dict[str, Any]) -> tuple[bytes, dict[str, Any]]:
    if not isinstance(raw, dict):
        raise TypeError("execution envelope must be a JSON object.")
    if raw.get("schema_version") != 1:
        raise ValueError("execution envelope schema_version must be 1.")

    request_raw = raw.get("request")
    if not isinstance(request_raw, dict):
        raise TypeError("execution envelope request must be a JSON object.")
    request = forecast_request_from_dict(request_raw)
    request_fingerprint = forecast_request_fingerprint(request)
    if request_fingerprint != raw.get("request_fingerprint"):
        raise ValueError("execution envelope request fingerprint mismatch.")

    model_route = _model_route_from_dict(raw.get("model_route"))
    if model_route.fingerprint() != raw.get("model_route_fingerprint"):
        raise ValueError("execution envelope model-route fingerprint mismatch.")

    runtime_policy = _runtime_policy_from_dict(raw.get("runtime_policy"))
    if runtime_policy.fingerprint() != raw.get("runtime_policy_fingerprint"):
        raise ValueError("execution envelope runtime-policy fingerprint mismatch.")

    job = ForecastJob(
        run_id="subprocess-worker",
        request=request,
        model_route=model_route,
        runtime_policy=runtime_policy,
    )
    if job.job_id != raw.get("job_id"):
        raise ValueError("execution envelope job_id does not self-verify.")

    result = execute_forecast_request(request, model_route)
    return forecast_result_artifact_bytes(result), {
        "pid": os.getpid(),
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "harness_version": _harness_version(),
        "request_fingerprint": request_fingerprint,
        "model_route_fingerprint": model_route.fingerprint(),
        "runtime_policy_fingerprint": runtime_policy.fingerprint(),
        "job_id": job.job_id,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--forecast-output", required=True)
    parser.add_argument("--metadata-output", required=True)
    args = parser.parse_args()

    input_path = Path(args.input)
    forecast_path = Path(args.forecast_output)
    metadata_path = Path(args.metadata_output)
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    forecast_bytes, metadata = execute_envelope(raw)
    forecast_path.write_bytes(forecast_bytes)
    metadata_path.write_text(
        json.dumps(
            metadata,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
