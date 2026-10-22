"""Verify one persisted outcome against retained inputs and durable facts."""

from tsfm_lab.adapters.evidence import verify_backend_evidence
from tsfm_lab.evaluation.contracts import build_evaluation_request
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.evidence import build_evaluation_evidence
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.study.artifacts import cell_path, read_json


def verify_cell(output, compiled, cell, run_id, runtime, evaluations):
    events = runtime.read_events(run_id)
    path = cell_path(output, cell)
    row = read_json(path)
    target = compiled.targets[cell.request_fingerprint]
    expected = {
        "cell_id": cell.cell_id,
        "case_id": cell.benchmark_case_id,
        "model_key": cell.sut_id,
        "run_id": run_id,
        "job_id": cell.expected_job_id,
        "request_fingerprint": cell.request_fingerprint,
        "target_fingerprint": target.fingerprint(),
    }
    if any(row.get(k) != v for k, v in expected.items()):
        raise ValueError("study row does not match the frozen cell identity.")
    request = runtime.load_request(run_id, cell.expected_job_id)
    if forecast_request_fingerprint(request) != cell.request_fingerprint:
        raise ValueError("stored request differs from lawful data materialization.")
    job = runtime.load_state(run_id).jobs[cell.expected_job_id]
    if (
        job.model_route_fingerprint != cell.model_route_fingerprint
        or job.runtime_policy_fingerprint != cell.runtime_policy_fingerprint
    ):
        raise ValueError("stored execution route/policy differs from the frozen plan.")
    if (
        evaluations.read_target_bytes(run_id, cell.expected_job_id, target.fingerprint())
        != target.to_bytes()
    ):
        raise ValueError("saved target differs from the retained source window.")
    evidence, forecast, metrics = None, None, ()
    if job.status is JobStatus.COMMITTED:
        evaluation = build_evaluation_request(runtime, run_id, cell.expected_job_id, target)
        route = next(
            plan.experiment.suts[0].model_route
            for plan in compiled.plans
            if plan.experiment.suts[0].sut_id == cell.sut_id
        )
        verify_backend_evidence(request, route, evaluation.forecast)
        forecast = evaluation.forecast
        completed = [
            e
            for e in events
            if e.job_id == cell.expected_job_id and e.event_type is RunEventType.FORECAST_COMPLETED
        ]
        event = completed[-1]
        if (
            row["elapsed_seconds"] != event.payload["elapsed_seconds"]
            or row["cache_hit"]
            != event.payload["execution_metadata"]["adapter_session"]["cache_hit"]
        ):
            raise ValueError("reported execution costs differ from durable events.")
    if row["status"] == "evaluated":
        if job.status is not JobStatus.COMMITTED:
            raise ValueError("evaluated study outcome requires a committed prediction.")
        evaluation_plan = compiled.cases[cell.benchmark_case_id].evaluation_plan
        metrics = evaluate_request(evaluation, evaluation_plan)
        if [m.to_dict() for m in metrics] != row["metrics"]:
            raise ValueError("saved scores differ from independently replayed metrics.")
        evidence = build_evaluation_evidence(run_id, evaluation_plan, metrics)
        if (
            evidence.evidence_id != row["evidence_id"]
            or evaluations.read_evidence_bytes(
                run_id, evaluation_plan.fingerprint(), evidence.evidence_id
            )
            != evidence.to_bytes()
        ):
            raise ValueError("saved evaluation evidence mismatch.")
    elif row["status"] == "execution_failed":
        if job.status is not JobStatus.FAILED:
            raise ValueError("reported execution failure differs from durable state.")
        failed = [
            e
            for e in events
            if e.job_id == cell.expected_job_id and e.event_type is RunEventType.JOB_FAILED
        ][-1]
        if (
            row["error_type"] != failed.payload["error_type"]
            or row["error"] != failed.payload["message"]
        ):
            raise ValueError("failure description differs from durable failure event.")
    elif row["status"] == "score_failed":
        if job.status is not JobStatus.COMMITTED:
            raise ValueError("scoring failure requires a committed prediction.")
        # Reproduce the recorded scoring exception instead of trusting
        # a mutable "failed" label for an otherwise valid prediction.
        try:
            evaluate_request(evaluation, compiled.cases[cell.benchmark_case_id].evaluation_plan)
        except Exception as exc:
            if type(exc).__name__ != row["error_type"] or str(exc) != row["error"]:
                raise ValueError("replayed scoring failure differs from saved failure.") from exc
        else:
            raise ValueError("reported scoring failure succeeds during replay.")
    else:
        raise ValueError("unknown study outcome status.")
    return row, request, target, forecast, metrics, evidence, job
