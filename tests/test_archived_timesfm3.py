"""Second native model evidence replays with core dependencies and no checkpoint."""

import json
import subprocess
import sys
from pathlib import Path

from tsfm_lab._internal.archive import extract_regular_files
from tsfm_lab._internal.artifact_io import read_json, verify_manifest
from tsfm_lab.adapters.timesfm3_native import verify_forecast_evidence
from tsfm_lab.core.forecast_artifact import forecast_result_from_artifact_bytes
from tsfm_lab.runtime.codec import forecast_request_from_dict
from tsfm_lab.runtime.job import ModelRoute

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1] / "evidence/timesfm3_native_v1"


@pytest.mark.parametrize(
    "label,expected,fingerprint",
    [
        ("ett", 16, "6c4cc936e7ae4195d61537fbe3d8b8dcc4eaed4a9fcd6d6e6aeef06ab294cbac"),
        ("seoul", 196, "5564e6b54498e370efc0fbc327b49e0d34166bd49fe9f2ce9cecdebe5c2243ea"),
    ],
)
def test_real_native_study_replays_without_backend_imports(label, expected, fingerprint):
    code = """
import json,sys
from tsfm_lab.study.bundle import verify_bundle
result=verify_bundle(sys.argv[1])
assert not any(n in sys.modules for n in ('torch','timesfm3','chronos','transformers','huggingface_hub'))
print(json.dumps(result))
"""
    process = subprocess.run(
        [sys.executable, "-c", code, str(ROOT / f"{label}.tar.gz")],
        check=True,
        text=True,
        capture_output=True,
    )
    result = json.loads(process.stdout)
    assert result["expected_cells"] == expected and result["status_counts"] == {
        "evaluated": expected
    }
    assert result["frozen_fingerprint"] == fingerprint
    if label == "ett":
        probe = result["mechanism_probes"][0]
        assert probe["status_counts"] == {"forecasted": 7} and probe["checks"]["status"] == "passed"
        assert probe["checks"]["check_policy"] == "contract_v2"
    # Detached reports must preserve original bytes, including native newlines.
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="timesfm3-report-") as directory:
        extract_regular_files(ROOT / f"{label}.tar.gz", directory)
        for suffix in ("json", "md"):
            assert (Path(directory) / f"report.{suffix}").read_bytes() == (
                ROOT / f"{label}_report.{suffix}"
            ).read_bytes()


def test_synthetic_official_differential_retains_request_binding_and_exact_arrays(tmp_path):
    extract_regular_files(ROOT / "official_api.tar.gz", tmp_path)
    verify_manifest(tmp_path)
    plan = read_json(tmp_path / "plan.json")
    assert set(plan["requests"]) == {"target_only", "rich_masked"}
    for label, raw in plan["requests"].items():
        request = forecast_request_from_dict(raw)
        result = forecast_result_from_artifact_bytes(
            (tmp_path / f"{label}.forecast.json").read_bytes()
        )
        verify_forecast_evidence(request, ModelRoute("timesfm3_native"), result)
        official = read_json(tmp_path / f"{label}.official.json")
        np.testing.assert_array_equal(result.point, np.asarray(official["point"], dtype=np.float32))
        np.testing.assert_array_equal(
            result.quantiles, np.asarray(official["quantiles"], dtype=np.float32)
        )
    assert read_json(tmp_path / "summary.json") == read_json(ROOT / "official_summary.json")
