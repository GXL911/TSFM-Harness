"""Verify retained inputs, durable facts and scores without model loading."""

from __future__ import annotations

import json
from pathlib import Path

from tsfm_lab._internal.canonical import fingerprint_json
from tsfm_lab.benchmark.governance import (
    AcceptancePolicy,
    CellObservation,
    evaluate_acceptance,
    resolve_experiment_evidence,
)
from tsfm_lab.benchmark.store import FileBenchmarkStore
from tsfm_lab.evaluation.contracts import build_evaluation_request
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.evidence import build_evaluation_evidence
from tsfm_lab.evaluation.store import FileEvaluationStore
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.state import JobStatus, RunStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study.artifacts import cell_path, read_json, run_id_for, verify_manifest
from tsfm_lab.study.frozen import load_frozen
from tsfm_lab.study.provenance import source_hashes
from tsfm_lab.study.report import render_markdown, summarize


def verify_study(output, *, check_report=True, verify_source=False):
    """Recompile retained data, replay events and re-score without model imports."""
    output = Path(output)
    verify_manifest(output)
    frozen, compiled = load_frozen(output)
    metadata_record = read_json(output / "run.json")
    if metadata_record["frozen_fingerprint"] != frozen["fingerprint"]:
        raise ValueError("run does not match the frozen study.")
    if verify_source:
        current = source_hashes()
        if current != metadata_record["repository"]["source_hashes"]:
            raise ValueError("current source differs from the recorded executing source.")
    runtime, evaluations, benchmarks = (
        FileRunStore(output / "runtime"),
        FileEvaluationStore(output / "evaluation"),
        FileBenchmarkStore(output / "benchmark"),
    )
    rows, expected_files, run_statuses, acceptance_records = [], set(), {}, {}
    for plan in compiled.plans:
        run_id = run_id_for(plan)
        state = runtime.reload_state(run_id)
        run_statuses[run_id] = state.status.value
        events = runtime.read_events(run_id)
        if events[0].payload.get("frozen_fingerprint") != frozen["fingerprint"]:
            raise ValueError("run start event is not bound to the frozen study.")
        if set(state.jobs) != {c.expected_job_id for c in plan.cells}:
            raise ValueError("durable jobs do not match the complete planned denominator.")
        if (
            all(j.status is JobStatus.COMMITTED for j in state.jobs.values())
            and state.status is not RunStatus.COMPLETED
        ):
            raise ValueError("fully committed study run lacks its completion event.")
        for kind, identity, payload in (
            (
                "benchmarks",
                plan.benchmark_fingerprint,
                plan.experiment.benchmark.identity_payload(),
            ),
            ("experiments", plan.experiment_fingerprint, plan.experiment.identity_payload()),
            ("plans", plan.plan_fingerprint, plan.identity_payload()),
        ):
            stored = json.loads(benchmarks.read_bytes(kind, identity))
            if stored != payload:
                raise ValueError("stored benchmark identity differs from the frozen plan.")
        observations = {}
        for cell in plan.cells:
            path = cell_path(output, cell)
            expected_files.add(path.name)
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
            job = state.jobs[cell.expected_job_id]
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
            evidence = None
            if job.status is JobStatus.COMMITTED:
                evaluation = build_evaluation_request(runtime, run_id, cell.expected_job_id, target)
                route = plan.experiment.suts[0].model_route
                if evaluation.forecast.model_name != route.model_name:
                    raise ValueError(
                        "committed forecast model name differs from the executing route."
                    )
                if route.model_name == "chronos2_direct":
                    from tsfm_lab.adapters.chronos2_direct import (
                        chronos2_payload_document,
                        chronos2_request_payload,
                    )

                    backend = chronos2_payload_document(chronos2_request_payload(request), request)
                    forecast_metadata = evaluation.forecast.metadata
                    if fingerprint_json(backend) != forecast_metadata["backend_input_sha256"]:
                        raise ValueError(
                            "Chronos2 backend input differs from the lawful saved request."
                        )
                    route_config = route.to_dict()
                    revision = route_config["adapter_kwargs"].get("revision")
                    if (
                        route.model_id is not None
                        and forecast_metadata["model_id"] != route.model_id
                    ):
                        raise ValueError("Chronos2 actual model ID differs from the frozen route.")
                    if revision is not None and forecast_metadata["requested_revision"] != revision:
                        raise ValueError(
                            "Chronos2 requested revision differs from the frozen route."
                        )
                    if (
                        revision is not None
                        and len(revision) == 40
                        and forecast_metadata["resolved_revision"] != revision
                    ):
                        raise ValueError("Chronos2 actual revision differs from the frozen route.")
                row["forecast"] = evaluation.forecast
                completed = [
                    e
                    for e in events
                    if e.job_id == cell.expected_job_id
                    and e.event_type is RunEventType.FORECAST_COMPLETED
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
                row.update(forecast=evaluation.forecast, metrics_objects=metrics)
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
                    evaluate_request(
                        evaluation, compiled.cases[cell.benchmark_case_id].evaluation_plan
                    )
                except Exception as exc:
                    if type(exc).__name__ != row["error_type"] or str(exc) != row["error"]:
                        raise ValueError(
                            "replayed scoring failure differs from saved failure."
                        ) from exc
                else:
                    raise ValueError("reported scoring failure succeeds during replay.")
            else:
                raise ValueError("unknown study outcome status.")
            observations[cell.cell_id] = CellObservation(
                run_id, cell.expected_job_id, job.status, evidence
            )
            row.update(request=request, target=target)
            rows.append(row)
        experiment_evidence = resolve_experiment_evidence(plan, observations)
        if (
            benchmarks.read_bytes("evidence", experiment_evidence.evidence_id)
            != experiment_evidence.to_bytes()
        ):
            raise ValueError("experiment denominator/evidence mismatch.")
        policy = AcceptancePolicy(policy_name="study-all-planned-cells")
        acceptance = evaluate_acceptance(plan, experiment_evidence, policy)
        record = read_json(output / "experiments" / f"{run_id}.json")
        acceptance_records[run_id] = acceptance.identity_payload()
        if record != {
            "evidence_id": experiment_evidence.evidence_id,
            "acceptance": acceptance.identity_payload(),
            "acceptance_id": acceptance.report_id,
        }:
            raise ValueError("study acceptance record mismatch.")
        if benchmarks.read_bytes("acceptance-policies", policy.fingerprint()) != policy.to_bytes():
            raise ValueError("saved acceptance policy mismatch.")
        if benchmarks.read_bytes("acceptance", acceptance.report_id) != acceptance.to_bytes():
            raise ValueError("saved acceptance report mismatch.")
    if {p.name for p in (output / "cells").glob("*.json")} != expected_files:
        raise ValueError("saved cells differ from the frozen plan denominator.")
    summary = summarize(compiled, rows)
    summary.update(
        schema_version=1,
        frozen_fingerprint=frozen["fingerprint"],
        run_statuses=run_statuses,
        metric_completeness=acceptance_records,
    )
    if check_report:
        if read_json(output / "report.json") != summary:
            raise ValueError("report differs from independently reconstructed results.")
        if (output / "report.md").read_text(encoding="utf-8") != render_markdown(
            compiled.config, summary
        ):
            raise ValueError("Markdown report differs from reconstructed results.")
    return summary
