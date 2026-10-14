"""Replay genuine committed evidence with core dependencies and no inference."""

import copy
import hashlib
import importlib.util
import json
import tarfile
from pathlib import Path

import pytest

from tsfm_lab.diagnostics.chronos2_native_ett import verify_study

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "evidence/native_chronos2_etth1/audit_bundle.tar.gz"
SPEC = importlib.util.spec_from_file_location(
    "native_bundle_verifier", ROOT / "scripts/verify_chronos2_native_bundle.py"
)
VERIFIER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFIER)


@pytest.fixture(scope="module")
def audit():
    with tarfile.open(BUNDLE, "r:gz") as archive:
        return json.load(archive.extractfile("primary/audit.json"))


def test_real_archive_replays_events_requests_forecasts_and_all_scores():
    summary = json.loads((BUNDLE.parent / "summary.json").read_text())
    assert hashlib.sha256(BUNDLE.read_bytes()).hexdigest() == summary["bundle"]["sha256"]
    result = VERIFIER.verify_bundle(BUNDLE)
    assert result["repeat_byte_identical_forecasts"] == 48
    for run in result["runs"].values():
        assert run["verified_jobs"] == 48 and run["failed_jobs"] == 0
        assert run["durable_events_verified"] == 244


@pytest.mark.parametrize("mutation", ["forecast", "dropped_cell", "task", "metric"])
def test_real_evidence_replay_rejects_corruption(audit, tmp_path, mutation):
    damaged = copy.deepcopy(audit)
    expected = {
        "forecast": "forecast digest",
        "dropped_cell": "membership",
        "task": "task definition",
        "metric": "metric records",
    }[mutation]
    if mutation == "forecast":
        damaged["records"][0]["forecast_artifact_sha256"] = "0" * 64
    elif mutation == "dropped_cell":
        damaged["records"].pop()
        damaged["expected_jobs"] -= 1
    elif mutation == "task":
        first = next(iter(damaged["task_specs"].values()))
        first["horizon"] += 1
    else:
        damaged["records"][0]["metrics"][0]["value"] += 1
    path = tmp_path / "damaged-audit.json"
    path.write_text(json.dumps(damaged))
    with pytest.raises(ValueError, match=expected):
        verify_study(path)


def test_real_archive_manifest_rejects_changed_runtime_event(tmp_path):
    changed = tmp_path / "changed.tar.gz"
    with tarfile.open(BUNDLE, "r:gz") as source, tarfile.open(changed, "w:gz") as destination:
        for member in source.getmembers():
            data = source.extractfile(member).read()
            if member.name == "primary/runtime/chronos2-native-etth1-0/events/000000000001.json":
                data = data.replace(b"run_started", b"job_started")
            import io

            destination.addfile(member, io.BytesIO(data))
    with pytest.raises(ValueError, match="file digest"):
        VERIFIER.verify_bundle(changed)
