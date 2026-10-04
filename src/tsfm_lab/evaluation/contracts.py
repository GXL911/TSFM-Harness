from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import numpy as np

from tsfm_lab.core.result import ForecastResult
from tsfm_lab.evaluation.artifacts import (
    forecast_artifact_sha256,
    forecast_result_from_artifact_bytes,
)
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.protocol.window import ForecastWindow
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.origin import ForecastOrigin

EVALUATION_TARGET_SCHEMA_VERSION = 1


def _target_payload(target: EvaluationTarget) -> dict[str, object]:
    return {
        "schema_version": EVALUATION_TARGET_SCHEMA_VERSION,
        "task_fingerprint": target.task_fingerprint,
        "origin": {
            "target_start_index": target.origin.target_start_index,
            "timestamp": target.origin.timestamp,
            "origin_id": target.origin.origin_id,
        },
        "series_key": list(target.series_key),
        "feature_names": list(target.feature_names),
        "values": target.values.tolist(),
    }


@dataclass(frozen=True)
class EvaluationTarget:
    """Canonical evaluation-only ground truth aligned to one forecast origin."""

    task_fingerprint: str
    origin: ForecastOrigin
    series_key: tuple[str, ...]
    feature_names: tuple[str, ...]
    values: np.ndarray = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.task_fingerprint, str) or not self.task_fingerprint:
            raise ValueError("task_fingerprint must be a non-empty string.")
        if not isinstance(self.origin, ForecastOrigin):
            raise TypeError("origin must be a ForecastOrigin.")
        if not isinstance(self.series_key, tuple) or not all(
            isinstance(value, str) for value in self.series_key
        ):
            raise TypeError("series_key must be a tuple of strings.")
        if not isinstance(self.feature_names, tuple) or not self.feature_names:
            raise ValueError("feature_names must be a non-empty tuple.")
        if not all(isinstance(value, str) and value for value in self.feature_names):
            raise TypeError("feature_names must contain non-empty strings.")
        if not isinstance(self.values, np.ndarray):
            raise TypeError("values must be a numpy array.")
        if self.values.ndim != 2:
            raise ValueError(f"values must have shape [H, F], got {self.values.shape}.")
        if self.values.shape[1] != len(self.feature_names):
            raise ValueError("feature_names must align with target feature dimension.")
        if not np.issubdtype(self.values.dtype, np.number):
            raise TypeError("values must contain numeric data.")

        frozen_values = np.asarray(self.values, dtype=np.float64).copy()
        if not np.isfinite(frozen_values).all():
            raise ValueError("values contains NaN or Inf.")
        frozen_values.setflags(write=False)
        object.__setattr__(self, "values", frozen_values)

    def to_dict(self) -> dict[str, object]:
        return _target_payload(self)

    def to_bytes(self) -> bytes:
        return json.dumps(
            self.to_dict(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")

    def fingerprint(self) -> str:
        return hashlib.sha256(self.to_bytes()).hexdigest()

    @classmethod
    def from_bytes(cls, data: bytes) -> EvaluationTarget:
        if not isinstance(data, bytes):
            raise TypeError("evaluation target data must be bytes.")
        try:
            raw = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("evaluation target must contain valid UTF-8 JSON.") from exc
        if not isinstance(raw, dict):
            raise TypeError("evaluation target root must be a JSON object.")
        if raw.get("schema_version") != EVALUATION_TARGET_SCHEMA_VERSION:
            raise ValueError(
                f"evaluation target schema_version must be {EVALUATION_TARGET_SCHEMA_VERSION}."
            )
        try:
            origin_raw = raw["origin"]
            if not isinstance(origin_raw, dict):
                raise TypeError("origin must be a JSON object.")
            return cls(
                task_fingerprint=str(raw["task_fingerprint"]),
                origin=ForecastOrigin(
                    target_start_index=int(origin_raw["target_start_index"]),
                    timestamp=origin_raw.get("timestamp"),
                    origin_id=origin_raw.get("origin_id"),
                ),
                series_key=tuple(str(value) for value in raw["series_key"]),
                feature_names=tuple(str(value) for value in raw["feature_names"]),
                values=np.asarray(raw["values"], dtype=np.float64),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("evaluation target contents are invalid.") from exc

    @classmethod
    def from_window(cls, window: ForecastWindow) -> EvaluationTarget:
        if not isinstance(window, ForecastWindow):
            raise TypeError("window must be a ForecastWindow.")
        return cls(
            task_fingerprint=window.task_fingerprint,
            origin=window.origin,
            series_key=tuple(window.series_key),
            feature_names=tuple(str(column) for column in window.evaluation_target.columns),
            values=window.evaluation_target.to_numpy(copy=True),
        )


@dataclass(frozen=True)
class EvaluationRequest:
    """Identity-bound input to metric computation for one committed forecast job."""

    run_id: str
    job_id: str
    task_fingerprint: str
    request_fingerprint: str
    model_route_fingerprint: str
    runtime_policy_fingerprint: str
    series_key: tuple[str, ...]
    origin: ForecastOrigin
    forecast_artifact_name: str
    forecast_artifact_sha256: str
    forecast_request: ForecastRequest = field(repr=False, compare=False)
    forecast: ForecastResult = field(repr=False, compare=False)
    target: EvaluationTarget = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        for label, value in (
            ("run_id", self.run_id),
            ("job_id", self.job_id),
            ("task_fingerprint", self.task_fingerprint),
            ("request_fingerprint", self.request_fingerprint),
            ("model_route_fingerprint", self.model_route_fingerprint),
            ("runtime_policy_fingerprint", self.runtime_policy_fingerprint),
            ("forecast_artifact_name", self.forecast_artifact_name),
            ("forecast_artifact_sha256", self.forecast_artifact_sha256),
        ):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{label} must be a non-empty string.")
        if len(self.forecast_artifact_sha256) != 64:
            raise ValueError("forecast_artifact_sha256 must be a SHA-256 hex digest.")
        try:
            int(self.forecast_artifact_sha256, 16)
        except ValueError as exc:
            raise ValueError("forecast_artifact_sha256 must be hexadecimal.") from exc
        if not isinstance(self.origin, ForecastOrigin):
            raise TypeError("origin must be a ForecastOrigin.")
        if not isinstance(self.forecast_request, ForecastRequest):
            raise TypeError("forecast_request must be a ForecastRequest.")
        if not isinstance(self.forecast, ForecastResult):
            raise TypeError("forecast must be a ForecastResult.")
        if not isinstance(self.target, EvaluationTarget):
            raise TypeError("target must be an EvaluationTarget.")

        if self.forecast_request.task_fingerprint != self.task_fingerprint:
            raise ValueError("forecast_request task does not match evaluation request.")
        if self.forecast_request.origin != self.origin:
            raise ValueError("forecast_request origin does not match evaluation request.")
        if self.forecast_request.series_key != self.series_key:
            raise ValueError("forecast_request series_key does not match evaluation request.")

        self.forecast.validate_request_alignment(self.forecast_request)
        if self.target.task_fingerprint != self.task_fingerprint:
            raise ValueError("target task_fingerprint does not match evaluation request.")
        if self.target.origin != self.origin:
            raise ValueError("target origin does not match evaluation request.")
        if self.target.series_key != self.series_key:
            raise ValueError("target series_key does not match evaluation request.")
        if self.target.feature_names != self.forecast_request.target_columns:
            raise ValueError("target features must match forecast_request target_columns.")
        if tuple(self.forecast.feature_names) != self.target.feature_names:
            raise ValueError("forecast feature_names must exactly match target feature_names.")
        if self.forecast.point.shape != self.target.values.shape:
            raise ValueError("forecast point shape must exactly match target shape.")

    @property
    def target_fingerprint(self) -> str:
        return self.target.fingerprint()


def build_evaluation_request(
    store: FileRunStore,
    run_id: str,
    job_id: str,
    target: EvaluationTarget,
    *,
    artifact_name: str = "forecast.json",
) -> EvaluationRequest:
    """Bind committed forecast bytes and evaluation-only truth into one request."""

    if not isinstance(store, FileRunStore):
        raise TypeError("store must be a FileRunStore.")
    if not isinstance(target, EvaluationTarget):
        raise TypeError("target must be an EvaluationTarget.")

    state = store.load_state(run_id)
    job = state.jobs.get(job_id)
    if job is None:
        raise ValueError(f"job {job_id!r} is not scheduled.")
    if job.status is not JobStatus.COMMITTED:
        raise ValueError("evaluation requires a durably committed forecast job.")

    request = store.load_request(run_id, job_id)
    if target.task_fingerprint != request.task_fingerprint:
        raise ValueError("evaluation target task does not match persisted forecast request.")
    if target.origin != request.origin:
        raise ValueError("evaluation target origin does not match persisted forecast request.")
    if target.series_key != request.series_key:
        raise ValueError("evaluation target series_key does not match persisted forecast request.")
    if target.feature_names != request.target_columns:
        raise ValueError("evaluation target features do not match request target_columns.")

    artifacts = [
        record
        for record in job.current_attempt_artifacts()
        if record.name == artifact_name
    ]
    if len(artifacts) != 1:
        raise FileNotFoundError(
            f"expected one committed forecast artifact {artifact_name!r} for job {job_id!r}."
        )
    record = artifacts[0]
    data = store.read_artifact(run_id, job_id, name=artifact_name)
    digest = forecast_artifact_sha256(data)
    if digest != record.sha256:
        raise RuntimeError("forecast artifact digest does not match committed artifact record.")
    forecast = forecast_result_from_artifact_bytes(data)

    return EvaluationRequest(
        run_id=run_id,
        job_id=job_id,
        task_fingerprint=job.task_fingerprint,
        request_fingerprint=job.request_fingerprint,
        model_route_fingerprint=job.model_route_fingerprint,
        runtime_policy_fingerprint=job.runtime_policy_fingerprint,
        series_key=request.series_key,
        origin=request.origin,
        forecast_artifact_name=artifact_name,
        forecast_artifact_sha256=digest,
        forecast_request=request,
        forecast=forecast,
        target=target,
    )
