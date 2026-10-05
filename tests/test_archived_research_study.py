"""Committed real-data evidence must replay without loading an ML backend."""

import json
import subprocess
import sys
import tarfile
from pathlib import Path

from tsfm_lab.study.bundle import verify_bundle

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/research_study_ett"


def test_committed_native_study_and_report_replay_without_backend_imports():
    code = """
import json, sys
from tsfm_lab.study.bundle import verify_bundle
result = verify_bundle(sys.argv[1])
assert not any(name in sys.modules for name in ('torch', 'chronos', 'transformers', 'fev'))
print(json.dumps(result))
"""
    process = subprocess.run(
        [sys.executable, "-c", code, str(EVIDENCE / "study.tar.gz")],
        check=True,
        text=True,
        capture_output=True,
    )
    result = json.loads(process.stdout)
    assert result["expected_cells"] == 144
    assert result["status_counts"] == {"evaluated": 144}
    assert set(result["run_statuses"].values()) == {"completed"}
    report = json.loads((EVIDENCE / "report.json").read_text())
    assert result["frozen_fingerprint"] == report["frozen_fingerprint"]
    with tarfile.open(EVIDENCE / "study.tar.gz", "r:gz") as archive:
        assert archive.extractfile("report.json").read() == (EVIDENCE / "report.json").read_bytes()
        assert archive.extractfile("report.md").read() == (EVIDENCE / "report.md").read_bytes()


def test_initial_failed_attempt_keeps_its_complete_denominator():
    result = verify_bundle(EVIDENCE / "missing_checkpoint_attempt.tar.gz")
    assert result["expected_cells"] == 144
    assert result["status_counts"] == {"evaluated": 32, "execution_failed": 112}
    assert result["run_statuses"]["study-chronos2"] == "running"
    assert result["run_statuses"]["study-last_value"] == "completed"


def test_committed_unified_mechanisms_replay_without_backend_imports():
    evidence = EVIDENCE.parent / "unified_mechanism_v1"
    code = """
import json, sys
from tsfm_lab.study.bundle import verify_bundle
result = verify_bundle(sys.argv[1])
assert not any(name in sys.modules for name in ('torch', 'chronos', 'transformers', 'fev'))
print(json.dumps(result))
"""
    process = subprocess.run(
        [sys.executable, "-c", code, str(evidence / "study.tar.gz")],
        check=True,
        text=True,
        capture_output=True,
    )
    result = json.loads(process.stdout)
    assert result["expected_cells"] == 1 and result["status_counts"] == {"evaluated": 1}
    probe = result["mechanism_probes"][0]
    assert probe["expected_cells"] == 7 and probe["status_counts"] == {"forecasted": 7}
    assert probe["checks"]["status"] == "passed"
    assert len(probe["outcomes"]) == 7
    with tarfile.open(evidence / "study.tar.gz", "r:gz") as archive:
        for name in ("report.json", "report.md"):
            assert archive.extractfile(name).read() == (evidence / name).read_bytes()
