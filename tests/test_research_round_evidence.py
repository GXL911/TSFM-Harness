"""The A7/Seoul research delivery replays from core dependencies alone."""

import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from tsfm_lab.study.bundle import verify_bundle

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


@pytest.mark.parametrize(
    "directory", ["electricity_a7_reconstruction_v2", "research_study_seoul", "timesfm3_native_v1"]
)
def test_delivery_checksums_cover_all_committed_payloads(directory):
    root = EVIDENCE / directory
    entries = {}
    for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        assert name not in entries
        entries[name] = digest
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
    assert set(entries) == {p.name for p in root.iterdir() if p.name != "SHA256SUMS"}


def test_a7_complete_ledger_replays_without_raw_files_or_backend_imports():
    code = """
import json, sys
from tempfile import TemporaryDirectory
from tsfm_lab._internal.archive import extract_regular_files
from tsfm_lab.diagnostics.electricity_benchmark import verify_benchmark
with TemporaryDirectory(prefix='a7-committed-replay-') as directory:
    extract_regular_files(sys.argv[1], directory)
    result = verify_benchmark(directory)
assert not any(name in sys.modules for name in ('torch', 'chronos', 'transformers', 'fev'))
print(json.dumps(result))
"""
    root = EVIDENCE / "electricity_a7_reconstruction_v2"
    process = subprocess.run(
        [sys.executable, "-c", code, str(root / "benchmark.tar.gz")],
        check=True,
        text=True,
        capture_output=True,
    )
    result = json.loads(process.stdout)
    assert result == json.loads((root / "summary.json").read_text(encoding="utf-8"))
    assert result["expected_cells"] == 2835
    assert result["counts"] == {"computed": 2835, "forecast_failed": 0, "evaluation_failed": 0}
    assert result["strict_acceptance"]
    assert result["cell_ledger_sha256"] == (
        "03ac33805577ceab902853ab808eaafcf620e9cb549359dd83b55e1ceb7f5642"
    )
    assert len(result["aggregates"]) == 66
    receipt = json.loads((root / "verification.json").read_text(encoding="utf-8"))
    assert receipt["independent_raw_preparations"] == 2
    assert receipt["ledger_bytes_equal"] and receipt["summary_bytes_equal"]
    with tarfile.open(root / "benchmark.tar.gz", "r:gz") as archive:
        assert archive.extractfile("summary.json").read() == (root / "summary.json").read_bytes()


def test_seoul_formal_predictions_and_report_replay_without_backend_imports():
    root = EVIDENCE / "research_study_seoul"
    code = """
import json, sys
from tsfm_lab.study.bundle import verify_bundle
result = verify_bundle(sys.argv[1])
assert not any(name in sys.modules for name in ('torch', 'chronos', 'transformers', 'fev'))
print(json.dumps(result))
"""
    process = subprocess.run(
        [sys.executable, "-c", code, str(root / "study.tar.gz")],
        check=True,
        text=True,
        capture_output=True,
    )
    result = json.loads(process.stdout)
    assert result["expected_cells"] == 196
    assert result["status_counts"] == {"evaluated": 196}
    assert set(result["run_statuses"].values()) == {"completed"}
    assert result["frozen_fingerprint"] == (
        "64b862010b7bb59c9ae0d2fd97db66f2b787fc669ca468c82657dc8b23fc78f8"
    )
    with tarfile.open(root / "study.tar.gz", "r:gz") as archive:
        for name in ("report.json", "report.md"):
            assert archive.extractfile(name).read() == (root / name).read_bytes()


def test_seoul_pilot_retry_keeps_the_original_failure_denominator_and_plan():
    root = EVIDENCE / "research_study_seoul"
    pilot = verify_bundle(root / "pilot.tar.gz")
    failed = verify_bundle(root / "initial_cache_failure.tar.gz")
    assert (
        pilot["frozen_fingerprint"]
        == failed["frozen_fingerprint"]
        == ("a37eb02e68718612a4abb16da37a4e0712e7933bcb96db7ff5f2b83bf3ec3301")
    )
    assert pilot["expected_cells"] == failed["expected_cells"] == 56
    assert pilot["status_counts"] == {"evaluated": 56}
    assert failed["status_counts"] == {"evaluated": 24, "execution_failed": 32}
