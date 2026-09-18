from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import traceback
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.execution.adapter import ForecastAdapterSession, execute_forecast_request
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


def _validated_job_from_envelope(raw: dict[str, Any]) -> tuple[ForecastJob, str]:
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
    return job, request_fingerprint


def _base_metadata(job: ForecastJob, request_fingerprint: str) -> dict[str, Any]:
    return {
        "pid": os.getpid(),
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "harness_version": _harness_version(),
        "request_fingerprint": request_fingerprint,
        "model_route_fingerprint": job.model_route.fingerprint(),
        "runtime_policy_fingerprint": job.runtime_policy.fingerprint(),
        "job_id": job.job_id,
    }


def execute_envelope(raw: dict[str, Any]) -> tuple[bytes, dict[str, Any]]:
    job, request_fingerprint = _validated_job_from_envelope(raw)
    result = execute_forecast_request(job.request, job.model_route)
    return forecast_result_artifact_bytes(result), _base_metadata(job, request_fingerprint)


def execute_envelope_in_session(
    raw: dict[str, Any],
    session: ForecastAdapterSession,
) -> tuple[bytes, dict[str, Any]]:
    job, request_fingerprint = _validated_job_from_envelope(raw)
    execution = session.execute(job.request, job.model_route)
    metadata = _base_metadata(job, request_fingerprint)
    metadata["adapter_session"] = {
        "session_id": execution.session_id,
        "model_route_fingerprint": execution.model_route_fingerprint,
        "cache_hit": execution.cache_hit,
    }
    return forecast_result_artifact_bytes(execution.forecast), metadata


def _canonical_json(raw: dict[str, Any]) -> str:
    return json.dumps(
        raw,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _write_json_atomic(path: Path, raw: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(_canonical_json(raw), encoding="utf-8")
    os.replace(temporary, path)


def _session_file(root: Path, name: object) -> Path:
    if not isinstance(name, str) or not name or Path(name).name != name:
        raise ValueError("persistent worker file names must be simple non-empty basenames.")
    return root / name


def _persistent_worker(session_root: Path) -> int:
    session_root.mkdir(parents=True, exist_ok=True)
    with ForecastAdapterSession() as session:
        _write_json_atomic(
            session_root / "ready.json",
            {
                "pid": os.getpid(),
                "python_executable": sys.executable,
                "python_version": platform.python_version(),
                "platform": platform.platform(),
                "harness_version": _harness_version(),
                "adapter_session_id": session.session_id,
            },
        )

        for line in sys.stdin:
            if not line.strip():
                continue
            try:
                command = json.loads(line)
            except json.JSONDecodeError:
                traceback.print_exc(file=sys.stderr)
                return 2
            if not isinstance(command, dict):
                return 2

            operation = command.get("op")
            if operation == "shutdown":
                return 0
            if operation != "execute":
                return 2

            command_id = command.get("command_id")
            if not isinstance(command_id, str) or not command_id:
                return 2
            status_path = _session_file(session_root, command.get("status_name"))
            try:
                input_path = _session_file(session_root, command.get("input_name"))
                forecast_path = _session_file(session_root, command.get("forecast_name"))
                metadata_path = _session_file(session_root, command.get("metadata_name"))
                raw = json.loads(input_path.read_text(encoding="utf-8"))
                forecast_bytes, metadata = execute_envelope_in_session(raw, session)
                forecast_path.write_bytes(forecast_bytes)
                metadata_path.write_text(_canonical_json(metadata), encoding="utf-8")
                _write_json_atomic(
                    status_path,
                    {"status": "ok", "command_id": command_id},
                )
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                _write_json_atomic(
                    status_path,
                    {
                        "status": "error",
                        "command_id": command_id,
                        "error_type": type(exc).__name__,
                        "message": str(exc),
                    },
                )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input")
    parser.add_argument("--forecast-output")
    parser.add_argument("--metadata-output")
    parser.add_argument("--persistent-session-root")
    args = parser.parse_args()

    if args.persistent_session_root is not None:
        if any((args.input, args.forecast_output, args.metadata_output)):
            parser.error("persistent worker mode cannot use one-shot output arguments")
        return _persistent_worker(Path(args.persistent_session_root))

    if not all((args.input, args.forecast_output, args.metadata_output)):
        parser.error("one-shot worker mode requires --input, --forecast-output, and --metadata-output")

    input_path = Path(args.input)
    forecast_path = Path(args.forecast_output)
    metadata_path = Path(args.metadata_output)
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    forecast_bytes, metadata = execute_envelope(raw)
    forecast_path.write_bytes(forecast_bytes)
    metadata_path.write_text(_canonical_json(metadata), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
