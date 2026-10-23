"""Real retained SDAC responses reproduce inputs and all 140 saved outcomes."""

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import pytest

from tsfm_lab.domains.electricity.entsoe_evidence import verify_entsoe_evidence

EVIDENCE = Path(__file__).parents[1] / "evidence/research_study_entsoe"


def test_raw_to_forecast_archive_replays_without_models_or_credentials():
    code = """
import sys
from tsfm_lab.domains.electricity.entsoe_cli import main
main()
assert not any(n in sys.modules for n in ('torch','chronos','transformers','entsoe','requests'))
"""
    result = subprocess.run(
        [sys.executable, "-c", code, "--verify-evidence", str(EVIDENCE)],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[1] / "src")},
        check=True,
        capture_output=True,
        text=True,
        timeout=180,
    )
    summary = json.loads(result.stdout)
    assert summary["expected_cells"] == 140
    assert summary["status_counts"] == {"evaluated": 140}
    assert summary["native_intervals_per_zone"] == [2980, 2980]
    assert summary["hourly_intervals_per_zone"] == [745, 745]
    assert summary["raw_to_inputs_verified"] and summary["mixed_auction_capture_rejected"]


def test_raw_response_corruption_is_rejected_before_score_replay(tmp_path):
    for name in ("study.tar.gz", "report.json", "mixed_capture.tar.gz"):
        shutil.copyfile(EVIDENCE / name, tmp_path / name)
    with tarfile.open(EVIDENCE / "collection.tar.gz", "r:gz") as source:
        with tarfile.open(tmp_path / "collection.tar.gz", "w:gz") as target:
            changed = False
            for member in source.getmembers():
                data = source.extractfile(member).read()
                if member.name.startswith("raw/") and not changed:
                    data += b"\n"
                    changed = True
                member.size = len(data)
                target.addfile(member, io.BytesIO(data))
    with pytest.raises(ValueError, match="raw response is missing or changed"):
        verify_entsoe_evidence(tmp_path)
