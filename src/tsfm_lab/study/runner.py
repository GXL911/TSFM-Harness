"""Freeze, execute and independently replay a bounded configurable study."""

from __future__ import annotations

import importlib.util
import json
import platform
import shutil
import subprocess
import sys
import time
from copy import deepcopy
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from tsfm_lab._internal.canonical import canonical_json, fingerprint_json, sha256_bytes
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
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.state import JobStatus, RunStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study.config import compile_config
from tsfm_lab.study.report import render_markdown, summarize


def _write_json(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_json(raw) + "\n", encoding="utf-8")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def prepare_study(config, output, *, data_root=None):
    """Retain exact CSVs and freeze all requests/cells without loading a model.

    ``config`` is either a mapping or a JSON path. File paths are resolved under
    ``data_root`` (the configuration's parent by default). Output must be empty.
    """
    config_path = None if isinstance(config, dict) else Path(config)
    raw = deepcopy(config) if config_path is None else _read_json(config_path)
    root = (
        Path(data_root)
        if data_root is not None
        else (config_path.parent if config_path else Path.cwd())
    )
    compiled = compile_config(raw, root)
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("study output must be an empty directory.")
    output.mkdir(parents=True, exist_ok=True)
    _write_json(output / "submitted_config.json", raw)
    frozen_config = deepcopy(raw)
    for source in frozen_config["sources"]:
        destination = f"inputs/{source['source_id']}.csv"
        path = output / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / source["path"], path)
        source["path"] = destination
        source["sha256"] = compiled.sources[source["source_id"]]["sha256"]
    owned = compile_config(frozen_config, output)
    frozen = {"schema_version": 1, "config": frozen_config, "compiled": owned.identity_payload()}
    frozen["fingerprint"] = fingerprint_json(frozen)
    _write_json(output / "frozen.json", frozen)
    return frozen


def _load_frozen(output):
    frozen = _read_json(output / "frozen.json")
    identity = {key: value for key, value in frozen.items() if key != "fingerprint"}
    if fingerprint_json(identity) != frozen["fingerprint"]:
        raise ValueError("frozen study fingerprint mismatch.")
    for source in frozen["config"]["sources"]:
        if source["path"] != f"inputs/{source['source_id']}.csv" or not source.get("sha256"):
            raise ValueError("frozen sources must be checksum-pinned, retained study inputs.")
    # Compilation from the exact retained CSVs checks source hashes, legality,
    # tasks, all request identities and the complete planned denominator.
    compiled = compile_config(frozen["config"], output)
    if canonical_json(compiled.identity_payload()) != canonical_json(frozen["compiled"]):
        raise ValueError("retained data/configuration does not reproduce the frozen study plan.")
    return frozen, compiled


def _run_id(plan):
    return "study-" + plan.experiment.suts[0].sut_id


def _cell_path(output, cell):
    return output / "cells" / f"{cell.cell_id}.json"


def _repository_provenance(source_commit):
    root = Path(__file__).resolve().parents[3]
    source_hashes = {
        str(p.relative_to(root)): sha256_bytes(p.read_bytes())
        for p in sorted(
            [
                *(root / "src/tsfm_lab").rglob("*.py"),
                *(root / "scripts").glob("*.py"),
                root / "pyproject.toml",
                root / "constraints/chronos2_native_cpu.txt",
            ]
        )
    }
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL
        ).strip()
        dirty = bool(
            subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    packages = {}
    for name in (
        "tsfm-harness",
        "numpy",
        "pandas",
        "torch",
        "chronos-forecasting",
        "transformers",
        "huggingface-hub",
        "fev",
    ):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    return {
        "published_source_commit": source_commit,
        "local_commit": commit,
        "dirty": dirty,
        "source_hashes": source_hashes,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": packages,
    }


def run_study(output, *, threads=None, source_commit=None, progress=None):
    """Execute a prepared study once, sharing one adapter session across windows.

    Model/score failures are retained and the remaining planned cells continue.
    This entry does not resume an interrupted process or retry failed cells.
    """
    output = Path(output)
    frozen, compiled = _load_frozen(output)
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
        "repository": _repository_provenance(source_commit),
    }
    _write_json(output / "run.json", run_metadata)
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
            run_id = _run_id(plan)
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
                        elapsed_seconds=result.elapsed_seconds,
                        cache_hit=json.loads(result.metadata_json)["adapter_session"]["cache_hit"],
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
                _write_json(_cell_path(output, cell), row)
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
            _write_json(
                output / "experiments" / f"{run_id}.json",
                {
                    "evidence_id": experiment_evidence.evidence_id,
                    "acceptance": acceptance.identity_payload(),
                    "acceptance_id": acceptance.report_id,
                },
            )
    finally:
        provider.close()
    _write_json(
        output / "completion.json",
        {
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "wall_seconds": time.perf_counter() - started,
        },
    )
    summary = verify_study(output, check_report=False)
    _write_json(output / "report.json", summary)
    (output / "report.md").write_text(render_markdown(compiled.config, summary), encoding="utf-8")
    manifest = {
        str(p.relative_to(output)): sha256_bytes(p.read_bytes())
        for p in sorted(output.rglob("*"))
        if p.is_file()
    }
    _write_json(output / "manifest.json", manifest)
    verify_study(output)
    return summary


def verify_study(output, *, check_report=True, verify_source=False):
    """Recompile retained data, replay events and re-score without model imports."""
    output = Path(output)
    if (output / "manifest.json").exists():
        manifest = _read_json(output / "manifest.json")
        files = {str(p.relative_to(output)) for p in output.rglob("*") if p.is_file()} - {
            "manifest.json"
        }
        if files != set(manifest):
            raise ValueError("study manifest file membership mismatch.")
        for name, digest in manifest.items():
            if sha256_bytes((output / name).read_bytes()) != digest:
                raise ValueError(f"study manifest checksum mismatch: {name}.")
    frozen, compiled = _load_frozen(output)
    metadata_record = _read_json(output / "run.json")
    if metadata_record["frozen_fingerprint"] != frozen["fingerprint"]:
        raise ValueError("run does not match the frozen study.")
    if verify_source:
        current = _repository_provenance(None)["source_hashes"]
        if current != metadata_record["repository"]["source_hashes"]:
            raise ValueError("current source differs from the recorded executing source.")
    runtime, evaluations, benchmarks = (
        FileRunStore(output / "runtime"),
        FileEvaluationStore(output / "evaluation"),
        FileBenchmarkStore(output / "benchmark"),
    )
    rows, expected_files, run_statuses, acceptance_records = [], set(), {}, {}
    for plan in compiled.plans:
        run_id = _run_id(plan)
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
            path = _cell_path(output, cell)
            expected_files.add(path.name)
            row = _read_json(path)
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
        record = _read_json(output / "experiments" / f"{run_id}.json")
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
        if _read_json(output / "report.json") != summary:
            raise ValueError("report differs from independently reconstructed results.")
        if (output / "report.md").read_text(encoding="utf-8") != render_markdown(
            compiled.config, summary
        ):
            raise ValueError("Markdown report differs from reconstructed results.")
    return summary
