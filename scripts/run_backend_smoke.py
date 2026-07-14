"""Run one real backend/checkpoint smoke and write an evidence manifest."""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from check_backend_env import check_backend  # noqa: E402
from tsfm_lab import forecast_zero_shot, make_fake_X  # noqa: E402
from tsfm_lab.evidence.schema import validate_evidence_manifest  # noqa: E402

BACKENDS = ("chronos2", "chronos2_direct", "timesfm", "moirai2", "toto2")
PACKAGE_NAMES = {
    "chronos2": ["autogluon.timeseries", "transformers", "torch"],
    "chronos2_direct": ["chronos-forecasting", "transformers", "torch"],
    "timesfm": ["transformers", "torch", "accelerate"],
    "moirai2": ["uni2ts", "gluonts", "torch"],
    "toto2": ["toto-2", "torch"],
}


def _package_versions(model_name: str) -> dict[str, str]:
    versions: dict[str, str] = {}
    for package_name in PACKAGE_NAMES[model_name]:
        try:
            versions[package_name] = metadata.version(package_name)
        except metadata.PackageNotFoundError:
            versions[package_name] = "not-installed"
    return versions


def _git_state() -> dict[str, Any]:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], text=True, stderr=subprocess.DEVNULL
            ).strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown"
        dirty = True
    return {"commit": commit, "dirty": dirty}


def _adapter_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if args.model in {"chronos2", "moirai2"}:
        if not args.frequency:
            raise ValueError(f"--frequency is required for {args.model}.")
        kwargs["freq"] = args.frequency
    if args.model == "chronos2":
        kwargs["temp_dir"] = args.temp_dir
    elif args.model == "chronos2_direct":
        kwargs["device_map"] = args.device
    elif args.model == "timesfm":
        kwargs.update(device=args.device, dtype=args.dtype)
    elif args.model == "toto2":
        kwargs.update(
            device=args.device,
            dtype=args.dtype,
            context_alignment_policy=args.toto2_context_alignment_policy,
        )
    return kwargs


def _default_output(model_name: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path("evidence/runs") / f"{model_name}_{stamp}.json"


def _serializable_metadata(raw: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(raw, default=str))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Execute a real backend checkpoint smoke and write evidence JSON."
    )
    parser.add_argument("--model", required=True, choices=BACKENDS)
    parser.add_argument("--context-length", type=int, default=64)
    parser.add_argument("--features", type=int, default=2)
    parser.add_argument("--horizon", type=int, default=4)
    parser.add_argument("--quantiles", default="0.1,0.5,0.9")
    parser.add_argument("--frequency", default=None)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--dtype", default="float32")
    parser.add_argument(
        "--toto2-context-alignment-policy",
        choices=["strict", "trim_left"],
        default="strict",
    )
    parser.add_argument("--temp-dir", default=".tsfm_lab_tmp")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--clean-environment",
        action="store_true",
        help="Mark clean-environment reproduction passed only when this command is run in a newly created environment.",
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    quantiles = [float(value.strip()) for value in args.quantiles.split(",") if value.strip()]
    output_path = args.output or _default_output(args.model)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    kwargs: dict[str, Any] = {}
    import_report: list[str] = []
    status = "failed"
    checks = {
        "real_package_import": "not_run",
        "checkpoint_smoke": "not_run",
        "clean_environment_reproduction": "not_run",
        "real_data_protocol": "not_run",
    }
    response: dict[str, Any]
    model_id: str | None = None

    try:
        kwargs = _adapter_kwargs(args)
        import_report = check_backend(args.model)
        checks["real_package_import"] = "passed"

        context = make_fake_X(T=args.context_length, F=args.features, seed=args.seed)
        result = forecast_zero_shot(
            X=context,
            quantiles=quantiles,
            pred_len=args.horizon,
            model_name=args.model,
            **kwargs,
        )
        result.validate()

        finite_outputs = bool(
            np.isfinite(result.point).all() and np.isfinite(result.quantiles).all()
        )
        if not finite_outputs:
            raise RuntimeError("Backend returned non-finite forecast values.")

        checks["checkpoint_smoke"] = "passed"
        if args.clean_environment:
            checks["clean_environment_reproduction"] = "passed"
        status = "passed"
        model_id = result.metadata.get("model_id")
        response = {
            "point_shape": list(result.point.shape),
            "quantiles_shape": list(result.quantiles.shape),
            "finite_outputs": finite_outputs,
            "point_kind": result.point_kind.value,
            "forecast_semantics": {
                "input_layout": result.semantics.input_layout.value,
                "cross_feature_semantics": result.semantics.cross_feature_semantics.value,
                "uncertainty_source": result.semantics.uncertainty_source.value,
                "uses_future_covariates": result.semantics.uses_future_covariates,
            },
            "metadata": _serializable_metadata(result.metadata),
        }
    except Exception as exc:
        if checks["real_package_import"] == "not_run":
            checks["real_package_import"] = "failed"
        elif checks["checkpoint_smoke"] == "not_run":
            checks["checkpoint_smoke"] = "failed"
        response = {"error_type": type(exc).__name__, "error": str(exc)}

    manifest = {
        "schema_version": 1,
        "evidence_kind": "backend_checkpoint_smoke",
        "model_name": args.model,
        "model_id": model_id,
        "created_at_utc": created_at,
        "repository": _git_state(),
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "packages": _package_versions(args.model),
            "device": args.device,
            "dtype": args.dtype,
            "package_check_report": import_report,
        },
        "request": {
            "context_shape": [args.context_length, args.features],
            "horizon": args.horizon,
            "quantiles": quantiles,
            "frequency": args.frequency,
            "adapter_kwargs": _serializable_metadata(kwargs),
        },
        "response": response,
        "checks": checks,
        "elapsed_seconds": round(time.perf_counter() - started, 6),
        "status": status,
    }

    validate_evidence_manifest(manifest)
    output_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    print(f"Wrote evidence manifest to: {output_path}")

    if status != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
