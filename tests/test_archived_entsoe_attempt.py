"""Replay the real collection failure without credentials or network access."""

from collections import Counter
import json
from pathlib import Path
import tarfile

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab.study.artifacts import read_json


def test_retained_collection_attempt_is_a_failure_not_a_study(tmp_path):
    root = Path(__file__).parents[1] / "evidence/entsoe_two_zone_v1"
    with tarfile.open(root / "collection_attempt.tar.gz", "r:gz") as archive:
        receipt = json.loads(archive.extractfile("downloads.json").read())
        assert receipt["zones"] == {}
        assert len(receipt["failed_requests"]) == 8
        assert Counter(r["status_code"] for r in receipt["failed_requests"]) == {599: 8}
        expected = {"protocol.json", "downloads.json"}
        for record in receipt["failed_requests"]:
            expected.add(record["path"])
            data = archive.extractfile(record["path"]).read()
            assert sha256_bytes(data) == record["sha256"]
            assert b"connectTimeout" in data
            assert "securityToken" not in record["query"]
        assert set(archive.getnames()) == expected
        assert len(archive.getmembers()) == len(expected)
        assert all(entry.isfile() for entry in archive.getmembers())
    status = read_json(root / "collection_status.json")
    assert status["model_calls"] == 0 and not status["data_admitted"]
