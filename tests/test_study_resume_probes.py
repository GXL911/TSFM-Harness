"""Mechanism requests share the study's restart/no-retry contract."""

import pytest

from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.study import prepare_study, resume_study, run_study, verify_study
from tsfm_lab.study.frozen import load_frozen
from test_study_refactor import config as config, unit_pipeline as unit_pipeline


def test_probe_committed_before_outcome_is_reused(config, unit_pipeline, tmp_path, monkeypatch):
    output = tmp_path / "output"
    prepare_study(config, output, data_root=tmp_path)
    suite = load_frozen(output)[1].probe_suites[0]
    original = FileRunStore.commit_job

    def interrupted(store, run_id, job_id):
        result = original(store, run_id, job_id)
        if run_id == suite.run_id:
            raise SystemExit(73)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(FileRunStore, "commit_job", interrupted)
        with pytest.raises(SystemExit):
            run_study(output)
    before = {p: p.read_bytes() for p in output.glob("probes/*/runtime/*/artifacts/*/*/forecast.json")}
    assert len(before) == 1
    result = resume_study(output)
    assert result["mechanism_probes"][0]["status_counts"] == {"forecasted": 7}
    assert all(p.read_bytes() == data for p, data in before.items())
    state = FileRunStore(output / "probes" / suite.probe_id / "runtime").load_state(suite.run_id)
    assert all(j.attempts == 1 and j.status is JobStatus.COMMITTED for j in state.jobs.values())
    assert verify_study(output) == result
