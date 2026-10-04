from __future__ import annotations

import hashlib
from dataclasses import dataclass

from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.execution.contracts import (
    CancellationToken,
    ExecutionContext,
    ExecutionPersistenceError,
    ExecutionProtocolError,
    ExecutionResult,
)
from tsfm_lab.execution.providers import ExecutionProvider
from tsfm_lab.runtime.job import ForecastJob
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore


FORECAST_ARTIFACT_NAME = "forecast.json"


@dataclass
class ExecutionCoordinator:
    """Translate provider effects into the one frozen V0.10 durable truth model."""

    store: FileRunStore
    provider: ExecutionProvider
    forecast_artifact_name: str = FORECAST_ARTIFACT_NAME

    def __post_init__(self) -> None:
        if not isinstance(self.store, FileRunStore):
            raise TypeError("store must be a FileRunStore.")
        if not isinstance(self.provider, ExecutionProvider):
            raise TypeError("provider must be an ExecutionProvider.")
        if not isinstance(self.forecast_artifact_name, str) or not self.forecast_artifact_name:
            raise ValueError("forecast_artifact_name must be a non-empty string.")

    def schedule_job(self, job: ForecastJob) -> None:
        self.store.schedule_job(job)

    def execute_job(
        self,
        job: ForecastJob,
        *,
        cancellation_token: CancellationToken | None = None,
    ) -> ExecutionResult:
        """Execute one scheduled resumable job and durably commit its forecast."""

        if not isinstance(job, ForecastJob):
            raise TypeError("job must be a ForecastJob.")
        job.validate_request_identity()
        state = self.store.load_state(job.run_id)
        scheduled = state.jobs.get(job.job_id)
        if scheduled is None:
            raise ValueError("job must be scheduled before execution.")
        if scheduled.request_fingerprint != job.request_fingerprint:
            raise RuntimeError("scheduled request identity does not match ForecastJob.")
        if scheduled.model_route_fingerprint != job.model_route.fingerprint():
            raise RuntimeError("scheduled model-route identity does not match ForecastJob.")
        if scheduled.runtime_policy_fingerprint != job.runtime_policy.fingerprint():
            raise RuntimeError("scheduled runtime-policy identity does not match ForecastJob.")
        if scheduled.status is JobStatus.COMMITTED:
            raise ValueError("committed jobs must not be executed again.")
        if scheduled.status not in {JobStatus.PENDING, JobStatus.FAILED}:
            raise ValueError(
                "job must be pending or failed before execution; recover interrupted jobs first."
            )

        started_event = self.store.start_job(job.run_id, job.job_id)
        attempt = int(started_event.payload["attempt"])
        context = ExecutionContext.from_job(
            job,
            attempt=attempt,
            cancellation_token=cancellation_token,
        )

        try:
            result = self.provider.execute(job, context)
            job.validate_request_identity()
            result.forecast.validate_request_alignment(job.request)
            if result.attempt != attempt:
                raise ExecutionProtocolError(
                    "provider result attempt does not match durable job attempt."
                )
            artifact_bytes = forecast_result_artifact_bytes(result.forecast)
            artifact_digest = hashlib.sha256(artifact_bytes).hexdigest()
            self.store.record_forecast_completed(
                job.run_id,
                job.job_id,
                payload={
                    **result.event_payload(),
                    "forecast_artifact_name": self.forecast_artifact_name,
                    "forecast_artifact_sha256": artifact_digest,
                },
            )
            self.store.commit_artifact(
                job.run_id,
                job.job_id,
                name=self.forecast_artifact_name,
                data=artifact_bytes,
            )
            self.store.commit_job(job.run_id, job.job_id)
            return result
        except Exception as exc:
            current = self.store.load_state(job.run_id).jobs.get(job.job_id)
            if current is not None and current.status in {
                JobStatus.RUNNING,
                JobStatus.SUCCEEDED_UNCOMMITTED,
            }:
                try:
                    self.store.record_job_failed(
                        job.run_id,
                        job.job_id,
                        error_type=type(exc).__name__,
                        message=str(exc),
                    )
                except Exception as persistence_exc:
                    raise ExecutionPersistenceError(
                        "execution failed and JobFailed could not be durably persisted; "
                        f"original={type(exc).__name__}: {exc}"
                    ) from persistence_exc
            raise
