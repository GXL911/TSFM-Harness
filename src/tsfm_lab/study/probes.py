"""Run and replay frozen mechanism jobs without creating accuracy scores."""

from __future__ import annotations

from collections import Counter

from tsfm_lab._internal.canonical import canonical_json, sha256_bytes
from tsfm_lab.adapters.evidence import verify_backend_evidence
from tsfm_lab.core.forecast_artifact import forecast_result_from_artifact_bytes
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.job import ForecastJob
from tsfm_lab.runtime.state import JobStatus, RunStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study.artifacts import read_json, write_json
from tsfm_lab.study.probe_plan import probe_checks
from tsfm_lab.study.recovery import bind_run, complete_if_committed, durable_outcome, recover_run


def validate_partial_probes(output, frozen, compiled):
    probe_root = output / "probes"
    if probe_root.exists() and not {p.name for p in probe_root.iterdir()} <= {
        suite.probe_id for suite in compiled.probe_suites
    }:
        raise ValueError("saved probes differ from the frozen denominator")
    for suite in compiled.probe_suites:
        root = output / "probes" / suite.probe_id
        if not {p.stem for p in (root / "cells").glob("*.json")} <= {c.label for c in suite.cases}:
            raise ValueError("saved probe cells differ from the frozen denominator")
        if (root / "plan.json").exists() and canonical_json(
            read_json(root / "plan.json")
        ) != canonical_json(suite.identity_payload()):
            raise ValueError("saved probe plan differs from the frozen mechanism denominator")
        store = FileRunStore(root / "runtime")
        jobs = [ForecastJob(suite.run_id, c.request, suite.route) for c in suite.cases]
        bind_run(
            store,
            suite.run_id,
            {"frozen_fingerprint": frozen["fingerprint"], "probe_fingerprint": suite.fingerprint()},
            jobs,
        )
        for case, job in zip(suite.cases, jobs):
            path = root / "cells" / (case.label + ".json")
            if path.exists():
                _verify_probe_cell(store, suite, case, job, read_json(path))


def execute_probes(output, frozen, compiled, provider, progress=None):
    from tsfm_lab.execution.coordinator import ExecutionCoordinator

    for suite in compiled.probe_suites:
        root = output / "probes" / suite.probe_id
        write_json(root / "plan.json", suite.identity_payload())
        store = FileRunStore(root / "runtime")
        coordinator = ExecutionCoordinator(store, provider)
        recover_run(
            store,
            suite.run_id,
            {
                "frozen_fingerprint": frozen["fingerprint"],
                "probe_fingerprint": suite.fingerprint(),
            },
        )
        for case in suite.cases:
            job = ForecastJob(suite.run_id, case.request, suite.route)
            path = root / "cells" / (case.label + ".json")
            if path.exists():
                continue
            if job.job_id not in store.load_state(suite.run_id).jobs:
                coordinator.schedule_job(job)
            row = {
                "label": case.label,
                "job_id": job.job_id,
                "request_fingerprint": job.request_fingerprint,
            }
            try:
                saved = durable_outcome(store, suite.run_id, job.job_id)
                if saved is None:
                    coordinator.execute_job(job)
                    saved = durable_outcome(store, suite.run_id, job.job_id)
                row.update(saved)
                row.setdefault("status", "forecasted")
            except Exception as exc:
                row.update(status="execution_failed", error_type=type(exc).__name__, error=str(exc))
            write_json(path, row)
            if progress:
                progress(f"mechanism {suite.probe_id} / {case.label}: {row['status']}")
        complete_if_committed(store, suite.run_id, len(suite.cases))
        write_json(root / "report.json", _verify_suite(root, frozen, suite))


def _verify_suite(root, frozen, suite):
    if canonical_json(read_json(root / "plan.json")) != canonical_json(suite.identity_payload()):
        raise ValueError("saved probe plan differs from the frozen mechanism denominator.")
    store = FileRunStore(root / "runtime")
    state, events = store.reload_state(suite.run_id), store.read_events(suite.run_id)
    if events[0].payload != {
        "frozen_fingerprint": frozen["fingerprint"],
        "probe_fingerprint": suite.fingerprint(),
    }:
        raise ValueError("probe run is not bound to its frozen study and plan.")
    jobs = {c.label: ForecastJob(suite.run_id, c.request, suite.route) for c in suite.cases}
    if set(state.jobs) != {j.job_id for j in jobs.values()}:
        raise ValueError("probe jobs differ from the complete frozen denominator.")
    forecasts, outcomes = {}, []
    for case in suite.cases:
        job = jobs[case.label]
        row = read_json(root / "cells" / (case.label + ".json"))
        forecast = _verify_probe_cell(store, suite, case, job, row)
        if forecast is not None:
            forecasts[case.label] = forecast
        outcomes.append(row)
    if {p.stem for p in (root / "cells").glob("*.json")} != set(jobs):
        raise ValueError("saved probe outcomes differ from the frozen denominator.")
    checks = {"status": "not_run"}
    if len(forecasts) == len(suite.cases):
        if state.status is not RunStatus.COMPLETED:
            raise ValueError("fully committed probe run lacks its completion event.")
        try:
            checks = {"status": "passed", **probe_checks(suite, forecasts)}
        except (ValueError, AssertionError) as exc:
            checks = {"status": "failed", "error_type": type(exc).__name__, "error": str(exc)}
    return {
        "probe_id": suite.probe_id,
        "probe_fingerprint": suite.fingerprint(),
        "scope": suite.identity_payload()["scope"],
        "expected_cells": len(suite.cases),
        "status_counts": dict(Counter(row["status"] for row in outcomes)),
        "run_status": state.status.value,
        "outcomes": outcomes,
        "checks": checks,
    }


def verify_probes(output, frozen, compiled):
    root = output / "probes"
    actual = {p.name for p in root.iterdir()} if root.exists() else set()
    if actual != {s.probe_id for s in compiled.probe_suites}:
        raise ValueError("saved mechanism suites differ from the frozen study.")
    summaries = []
    for suite in compiled.probe_suites:
        summary = _verify_suite(root / suite.probe_id, frozen, suite)
        if read_json(root / suite.probe_id / "report.json") != summary:
            raise ValueError("mechanism report differs from independently replayed checks.")
        summaries.append(summary)
    return summaries


def _verify_probe_cell(store, suite, case, job, row):
    forecast = None
    events = store.read_events(suite.run_id)
    request = store.load_request(suite.run_id, job.job_id)
    if (
        row.get("label") != case.label
        or row.get("job_id") != job.job_id
        or row.get("request_fingerprint") != job.request_fingerprint
        or forecast_request_fingerprint(request) != job.request_fingerprint
    ):
        raise ValueError("probe request/outcome differs from the predeclared transformation.")
    stored_job = store.load_state(suite.run_id).jobs[job.job_id]
    if (
        stored_job.task_fingerprint != case.task.fingerprint()
        or stored_job.model_route_fingerprint != suite.route.fingerprint()
        or stored_job.runtime_policy_fingerprint != job.runtime_policy.fingerprint()
    ):
        raise ValueError("probe task, route or runtime policy identity mismatch.")
    if row["status"] == "forecasted":
        if stored_job.status is not JobStatus.COMMITTED:
            raise ValueError("probe forecast requires a committed job.")
        records = [r for r in stored_job.current_attempt_artifacts() if r.name == "forecast.json"]
        data = store.read_artifact(suite.run_id, job.job_id, name="forecast.json")
        if len(records) != 1 or records[0].sha256 != sha256_bytes(data):
            raise ValueError("probe forecast differs from its committed artifact.")
        forecast = forecast_result_from_artifact_bytes(data)
        forecast.validate_request_alignment(request)
        verify_backend_evidence(request, suite.route, forecast)
        event = [
            e
            for e in events
            if e.job_id == job.job_id and e.event_type is RunEventType.FORECAST_COMPLETED
        ][-1]
        if (
            row["elapsed_seconds"] != event.payload["elapsed_seconds"]
            or row["cache_hit"]
            != event.payload["execution_metadata"]["adapter_session"]["cache_hit"]
        ):
            raise ValueError("probe costs differ from durable execution events.")
    elif row["status"] == "execution_failed":
        if stored_job.status is not JobStatus.FAILED:
            raise ValueError("probe failure differs from durable job state.")
        event = [
            e for e in events if e.job_id == job.job_id and e.event_type is RunEventType.JOB_FAILED
        ][-1]
        if (
            row["error_type"] != event.payload["error_type"]
            or row["error"] != event.payload["message"]
        ):
            raise ValueError("probe failure differs from its durable exception.")
    else:
        raise ValueError("unknown mechanism outcome status.")
    return forecast
