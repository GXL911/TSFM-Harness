"""Execute the frozen denominator through existing sessions and stores."""

from __future__ import annotations

import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from tsfm_lab.benchmark.dispatch import execute_plan_cell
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
from tsfm_lab.execution.coordinator import ExecutionCoordinator
from tsfm_lab.execution.providers import InProcessProvider
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study.artifacts import cell_path, run_id_for, write_json, write_manifest
from tsfm_lab.study.frozen import load_frozen
from tsfm_lab.study.provenance import repository_provenance
from tsfm_lab.study.probes import execute_probes
from tsfm_lab.study.replay import verify_study
from tsfm_lab.study.report import render_markdown


def run_study(output, *, threads=None, source_commit=None, progress=None):
    """Execute a prepared study once, sharing one adapter session across windows.

    Model/score failures are retained and the remaining planned cells continue.
    This entry does not resume an interrupted process or retry failed cells.
    """
    output = Path(output)
    frozen, compiled = load_frozen(output)
    if (output / "runtime").exists() or (output / "run.json").exists():
        raise ValueError("study was already started; prepare a fresh output directory.")
    if threads is not None:
        if type(threads) is not int or threads < 1:
            raise ValueError("threads must be a positive integer.")
        if importlib.util.find_spec("torch") is not None:
            import torch

            torch.set_num_threads(threads)
    run_metadata = {
        "schema_version": 1,
        "frozen_fingerprint": frozen["fingerprint"],
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "threads_requested": threads,
        "repository": repository_provenance(
            source_commit,
            model_routes=tuple(p.experiment.suts[0].model_route for p in compiled.plans),
        ),
    }
    write_json(output / "run.json", run_metadata)
    started = time.perf_counter()
    runtime, evaluations, benchmarks = (
        FileRunStore(output / "runtime"),
        FileEvaluationStore(output / "evaluation"),
        FileBenchmarkStore(output / "benchmark"),
    )
    provider = InProcessProvider()
    coordinator = ExecutionCoordinator(runtime, provider)
    try:
        for plan in compiled.plans:
            run_id = run_id_for(plan)
            benchmarks.persist_benchmark(plan.experiment.benchmark)
            benchmarks.persist_experiment(plan.experiment)
            benchmarks.persist_plan(plan)
            runtime.start_run(run_id, payload={"frozen_fingerprint": frozen["fingerprint"]})
            observations = {}
            for cell in plan.cells:
                target = compiled.targets[cell.request_fingerprint]
                evaluations.persist_target(run_id, cell.expected_job_id, target)
                row = {
                    "cell_id": cell.cell_id,
                    "case_id": cell.benchmark_case_id,
                    "model_key": cell.sut_id,
                    "run_id": run_id,
                    "job_id": cell.expected_job_id,
                    "request_fingerprint": cell.request_fingerprint,
                    "target_fingerprint": target.fingerprint(),
                }
                evidence = None
                try:
                    result = execute_plan_cell(
                        plan, cell.cell_id, run_id=run_id, coordinator=coordinator
                    )
                    row.update(
                        elapsed_seconds=result.elapsed_seconds,
                        cache_hit=json.loads(result.metadata_json)["adapter_session"]["cache_hit"],
                    )
                    evaluation = build_evaluation_request(
                        runtime, run_id, cell.expected_job_id, target
                    )
                    evaluation_plan = compiled.cases[cell.benchmark_case_id].evaluation_plan
                    metrics = evaluate_request(evaluation, evaluation_plan)
                    evidence = build_evaluation_evidence(run_id, evaluation_plan, metrics)
                    evaluations.persist_evidence(evidence)
                    row.update(
                        status="evaluated",
                        metrics=[m.to_dict() for m in metrics],
                        evidence_id=evidence.evidence_id,
                    )
                except Exception as exc:
                    job = runtime.load_state(run_id).jobs.get(cell.expected_job_id)
                    row.update(
                        status="score_failed"
                        if job is not None and job.status is JobStatus.COMMITTED
                        else "execution_failed",
                        error_type=type(exc).__name__,
                        error=str(exc),
                    )
                write_json(cell_path(output, cell), row)
                job = runtime.load_state(run_id).jobs.get(cell.expected_job_id)
                if job is not None:
                    observations[cell.cell_id] = CellObservation(
                        run_id, cell.expected_job_id, job.status, evidence
                    )
                if progress:
                    progress(
                        f"{cell.benchmark_case_id} / {cell.sut_id} origin={cell.origin_target_start_index}: {row['status']}"
                    )
            if len(runtime.load_state(run_id).committed_job_ids) == len(plan.cells):
                runtime.complete_run(run_id)
            experiment_evidence = resolve_experiment_evidence(plan, observations)
            benchmarks.persist_evidence(experiment_evidence)
            policy = AcceptancePolicy(policy_name="study-all-planned-cells")
            acceptance = evaluate_acceptance(plan, experiment_evidence, policy)
            benchmarks.persist_acceptance_policy(policy)
            benchmarks.persist_acceptance(acceptance)
            write_json(
                output / "experiments" / f"{run_id}.json",
                {
                    "evidence_id": experiment_evidence.evidence_id,
                    "acceptance": acceptance.identity_payload(),
                    "acceptance_id": acceptance.report_id,
                },
            )
        execute_probes(output, frozen, compiled, provider, progress)
    finally:
        provider.close()
    write_json(
        output / "completion.json",
        {
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "wall_seconds": time.perf_counter() - started,
        },
    )
    summary = verify_study(output, check_report=False)
    write_json(output / "report.json", summary)
    (output / "report.md").write_text(render_markdown(compiled.config, summary), encoding="utf-8")
    write_manifest(output)
    verify_study(output)
    return summary
