"""Verify retained inputs, durable facts and scores without model loading."""

from __future__ import annotations

import json
from pathlib import Path

from tsfm_lab.benchmark.governance import (
    AcceptancePolicy,
    CellObservation,
    evaluate_acceptance,
    resolve_experiment_evidence,
)
from tsfm_lab.benchmark.store import FileBenchmarkStore
from tsfm_lab.evaluation.store import FileEvaluationStore
from tsfm_lab.runtime.state import JobStatus, RunStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study.artifacts import cell_path, read_json, run_id_for, verify_manifest
from tsfm_lab.study.cell_replay import verify_cell
from tsfm_lab.study.frozen import load_frozen
from tsfm_lab.study.provenance import source_hashes
from tsfm_lab.study.report import render_markdown
from tsfm_lab.study.analysis import summarize
from tsfm_lab.study.outcomes import StudyOutcome
from tsfm_lab.study.probes import verify_probes


def verify_study(output, *, check_report=True, verify_source=False):
    """Recompile retained data, replay events and re-score without model imports."""
    output = Path(output)
    verify_manifest(output)
    frozen, compiled = load_frozen(output)
    metadata_record = read_json(output / "run.json")
    if metadata_record["frozen_fingerprint"] != frozen["fingerprint"]:
        raise ValueError("run does not match the frozen study.")
    if verify_source:
        if not metadata_record["repository"].get("source_hashes"):
            raise ValueError("source snapshot was not recorded; start with --record-source to use --verify-source")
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
            expected_files.add(cell_path(output, cell).name)
            row, request, target, forecast, metrics, evidence, job = verify_cell(
                output, compiled, cell, run_id, runtime, evaluations
            )
            observations[cell.cell_id] = CellObservation(
                run_id, cell.expected_job_id, job.status, evidence
            )
            rows.append(
                StudyOutcome.from_verified(
                    row, request=request, target=target, forecast=forecast, metrics=metrics
                )
            )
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
    mechanisms = verify_probes(output, frozen, compiled)
    if mechanisms:
        summary["mechanism_probes"] = mechanisms
    if check_report:
        if read_json(output / "report.json") != summary:
            raise ValueError("report differs from independently reconstructed results.")
        if (output / "report.md").read_text(encoding="utf-8") != render_markdown(
            compiled.config, summary
        ):
            raise ValueError("Markdown report differs from reconstructed results.")
    return summary
