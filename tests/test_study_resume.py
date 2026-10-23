"""Restart real subprocesses after durable boundaries; reuse saved forecasts."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tsfm_lab.study import prepare_study, resume_study, run_study, verify_study
from tsfm_lab.study.artifacts import read_json
from tsfm_lab.study.recovery import study_lock
from test_study_workflow import study_config as study_config


CRASH_PROGRAM = """
import os, sys
from pathlib import Path
from tsfm_lab.study import run_study
import tsfm_lab.study.execution as execution
from tsfm_lab.runtime.store import FileRunStore
stage, output = sys.argv[1:]
def wrap(cls, name, when):
    original = getattr(cls, name)
    def call(*a, **kw):
        if when == 'before': os._exit(73)
        result = original(*a, **kw)
        os._exit(73)
    setattr(cls, name, call)
if stage == 'forecast': wrap(FileRunStore, 'commit_job', 'after')
if stage == 'artifact': wrap(FileRunStore, 'commit_artifact', 'after')
if stage == 'score': wrap(execution, 'build_evaluation_evidence', 'before')
if stage == 'cell':
    original = execution.write_json
    def write(path, raw):
        original(path, raw)
        if path.parent.name == 'cells' and raw.get('status') == 'evaluated': os._exit(73)
    execution.write_json = write
if stage == 'seal': wrap(execution, 'write_manifest', 'before')
if stage == 'sealed': wrap(execution, 'write_manifest', 'after')
run_study(output)
"""


def child(code, *args):
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).parents[1] / "src")}
    return subprocess.run(
        [sys.executable, "-c", code, *map(str, args)],
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )


def forecasts(output):
    return {
        p.relative_to(output).as_posix(): p.read_bytes()
        for p in output.glob("runtime/*/artifacts/*/*/forecast.json")
    }


def semantic(summary):
    # Costs and cache warmth belong to actual execution, including restarts.
    return {k: v for k, v in summary.items() if k != "costs"}


@pytest.mark.parametrize("stage", ["artifact", "forecast", "score", "cell", "seal", "sealed"])
def test_killed_process_resumes_without_reexecuting_committed_predictions(
    study_config,
    tmp_path,
    stage,
    monkeypatch,
):
    reference, output = tmp_path / "reference", tmp_path / "interrupted"
    prepare_study(study_config, reference, data_root=tmp_path)
    expected = run_study(reference)
    prepare_study(study_config, output, data_root=tmp_path)
    result = child(CRASH_PROGRAM, stage, output)
    assert result.returncode == 73, result.stderr
    before = forecasts(output)
    assert before
    old_cells = {p: p.read_bytes() for p in (output / "cells").glob("*.json")}
    original = __import__("tsfm_lab.execution.coordinator", fromlist=["ExecutionCoordinator"])
    execute = original.ExecutionCoordinator.execute_job

    def guard(self, job, **kwargs):
        assert not any(job.job_id in key for key in before), "reexecuted a durable prediction"
        return execute(self, job, **kwargs)

    monkeypatch.setattr(original.ExecutionCoordinator, "execute_job", guard)
    actual = resume_study(output)
    assert semantic(actual) == semantic(expected)
    assert forecasts(output) == forecasts(reference)
    assert all(p.read_bytes() == data for p, data in old_cells.items())
    assert all(forecasts(output)[key] == data for key, data in before.items())
    assert verify_study(output) == actual
    sealed = {p: p.read_bytes() for p in output.rglob("*") if p.is_file()}
    monkeypatch.setattr(
        original.ExecutionCoordinator,
        "execute_job",
        lambda *a, **k: pytest.fail("sealed study executed"),
    )
    assert resume_study(output) == actual
    assert all(p.read_bytes() == data for p, data in sealed.items())
    assert len(sealed) == len([p for p in output.rglob("*") if p.is_file()])


def test_failure_is_retained_even_when_process_dies_before_cell_save(study_config, tmp_path):
    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    result = child(
        """
import os, sys
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study import run_study
original = FileRunStore.record_job_failed
def failed(*a, **kw):
    original(*a, **kw)
    os._exit(73)
FileRunStore.record_job_failed = failed
run_study(sys.argv[1])
""",
        output,
    )
    assert result.returncode == 73, result.stderr
    summary = resume_study(output)
    assert summary["status_counts"] == {"evaluated": 6, "execution_failed": 2}
    events = [read_json(p) for p in output.glob("runtime/*/events/*.json")]
    assert all(e["payload"]["attempt"] == 1 for e in events if e["event_type"] == "job_started")


def test_inflight_without_artifact_becomes_explicit_failure(study_config, tmp_path):
    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    result = child(
        """
import os, sys
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study import run_study
original = FileRunStore.start_job
def started(store, run_id, job_id):
    result = original(store, run_id, job_id)
    request = store.load_request(run_id, job_id)
    # Select a legal target-only baseline request, independently of cell order.
    if not request.past_covariates and not request.future_covariates:
        os._exit(73)
    return result
FileRunStore.start_job = started
run_study(sys.argv[1])
""",
        output,
    )
    assert result.returncode == 73, result.stderr
    summary = resume_study(output)
    assert summary["status_counts"] == {"evaluated": 5, "execution_failed": 3}
    assert sum(f["error_type"] == "InterruptedExecution" for f in summary["failures"]) == 1


def test_other_writer_is_rejected_and_lock_is_external(study_config, tmp_path):
    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    with study_lock(output):
        result = child(
            "from tsfm_lab.study import run_study; import sys; run_study(sys.argv[1])", output
        )
        assert result.returncode != 0 and "another process" in result.stderr
        with pytest.raises(ValueError, match="another process"):
            prepare_study(study_config, output, data_root=tmp_path)
    assert not list(output.glob("*lock*"))
    run_study(output)


@pytest.mark.parametrize("corruption", ["input", "artifact", "cell", "frozen", "manifest"])
def test_resume_refuses_corruption_before_model_load(
    study_config, tmp_path, corruption, monkeypatch
):
    import tsfm_lab.execution.adapter as adapter

    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    assert (
        child(CRASH_PROGRAM, "seal" if corruption == "manifest" else "cell", output).returncode
        == 73
    )
    if corruption == "input":
        (output / "inputs/example.csv").write_bytes(b"bad")
    elif corruption == "artifact":
        next(output.glob("runtime/*/artifacts/*/*/forecast.json")).write_bytes(b"{}")
    elif corruption == "cell":
        p = next(p for p in (output / "cells").glob("*.json") if "metrics" in read_json(p))
        row = read_json(p)
        row["metrics"][0]["value"] += 1
        p.write_text(json.dumps(row))
    elif corruption == "frozen":
        p = output / "frozen.json"
        raw = read_json(p)
        raw["config"]["name"] += "tamper"
        p.write_text(json.dumps(raw))
    else:
        (output / "manifest.json").write_text("{}")
    monkeypatch.setattr(
        adapter, "get_forecaster", lambda *a, **kw: pytest.fail("corrupt study loaded a model")
    )
    with pytest.raises((ValueError, RuntimeError)):
        resume_study(output)


def test_source_snapshot_is_optional_and_cli_summary_is_concise(
    study_config, tmp_path, monkeypatch
):
    import tsfm_lab.study.provenance as provenance

    output = tmp_path / "output"
    prepare_study(study_config, output, data_root=tmp_path)
    monkeypatch.setattr(
        provenance, "source_hashes", lambda: pytest.fail("default execution hashed source")
    )
    run_study(output)
    assert read_json(output / "run.json")["repository"]["source_hashes"] is None
    with pytest.raises(ValueError, match="not recorded"):
        verify_study(output, verify_source=True)
    result = child("from tsfm_lab.study.cli import main; main()", "--resume", output)
    assert result.returncode == 1  # original failed cells remain visible in CLI exit status
    assert "frozen_fingerprint" not in json.loads(result.stdout.splitlines()[-1])
