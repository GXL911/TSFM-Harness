"""Verify an archived native study, including durable events and every saved file."""

from __future__ import annotations

import argparse
import hashlib
import json
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

from tsfm_lab.diagnostics.chronos2_native_ett import PLAN, verify_study
from tsfm_lab.evaluation.evidence import build_evaluation_evidence
from tsfm_lab.evaluation.records import MetricRecord
from tsfm_lab.evaluation.store import FileEvaluationStore
from tsfm_lab.runtime.codec import canonical_request_json
from tsfm_lab.runtime.state import JobStatus, RunStatus
from tsfm_lab.runtime.store import FileRunStore


def _read_members(path):
    members = {}
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive.getmembers():
            name = PurePosixPath(entry.name)
            if (
                not entry.isfile()
                or name.is_absolute()
                or ".." in name.parts
                or str(name) != entry.name
                or entry.name in members
            ):
                raise ValueError("archive requires unique, relative, regular-file paths.")
            members[entry.name] = archive.extractfile(entry).read()
    manifest = json.loads(members.pop("file_manifest.json"))
    if manifest["schema_version"] != 1 or set(manifest["files"]) != set(members):
        raise ValueError("archive file membership differs from its manifest.")
    for name, data in members.items():
        recorded = manifest["files"][name]
        if (
            len(data) != recorded["size_bytes"]
            or hashlib.sha256(data).hexdigest() != recorded["sha256"]
        ):
            raise ValueError("archive file digest mismatch: " + name)
    return members


def _verify_stores(root, audit):
    store = FileRunStore(root / "runtime")
    evaluation_store = FileEvaluationStore(root / "evaluation")
    run_ids = {row["run_id"] for row in audit["records"]}
    states = {run_id: store.load_state(run_id) for run_id in run_ids}
    expected = {(row["run_id"], row["job_id"]) for row in audit["records"]}
    actual = {(run_id, job_id) for run_id, state in states.items() for job_id in state.jobs}
    if expected != actual or any(
        state.status is not RunStatus.COMPLETED for state in states.values()
    ):
        raise ValueError("durable run membership or completion differs from the audit.")
    for row in audit["records"]:
        run_id, job_id = row["run_id"], row["job_id"]
        state = states[run_id].jobs[job_id]
        if (
            state.status is not JobStatus.COMMITTED
            or state.task_fingerprint != row["task_fingerprint"]
            or state.request_fingerprint != row["request_fingerprint"]
            or state.model_route_fingerprint != row["model_route_fingerprint"]
            or state.runtime_policy_fingerprint != row["runtime_policy_fingerprint"]
        ):
            raise ValueError("durable job identity or status differs from the audit.")
        request = store.load_request(run_id, job_id)
        if canonical_request_json(request) != row["request_json"]:
            raise ValueError("durable request differs from the audit.")
        data = store.read_artifact(run_id, job_id, name="forecast.json")
        if data.decode() != row["forecast_artifact_json"]:
            raise ValueError("durable forecast differs from the audit.")
        target = evaluation_store.load_target(run_id, job_id, row["target_fingerprint"])
        if target.to_dict() != row["target"]:
            raise ValueError("durable evaluation target differs from the audit.")
        metrics = tuple(MetricRecord.from_dict(raw) for raw in row["metrics"])
        evidence = build_evaluation_evidence(run_id, PLAN, metrics)
        saved = evaluation_store.read_evidence_bytes(
            run_id, PLAN.fingerprint(), row["evaluation_evidence_id"]
        )
        if saved != evidence.to_bytes():
            raise ValueError("durable evaluation evidence differs from replayed metrics.")
    return sum(len(store.read_events(run_id)) for run_id in run_ids)


def verify_bundle(path: Path, *, official=False, verify_source=False):
    members = _read_members(path)
    results, audits = {}, {}
    with tempfile.TemporaryDirectory(prefix="chronos2-native-replay-") as directory:
        root = Path(directory)
        for name, data in members.items():
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        for label in ("primary", "repeat"):
            run_root = root / label
            audit = json.loads((run_root / "audit.json").read_text())
            result = verify_study(run_root / "audit.json", official=official)
            if result["failed_jobs"]:
                raise ValueError("committed evidence contains failed jobs.")
            result["durable_events_verified"] = _verify_stores(run_root, audit)
            if verify_source:
                source_root = Path(__file__).resolve().parents[1]
                for name, sha in audit["repository"]["source_hashes"].items():
                    if hashlib.sha256((source_root / name).read_bytes()).hexdigest() != sha:
                        raise ValueError("current runtime source differs from evidence: " + name)
            results[label], audits[label] = result, audit
    forecasts = [
        {
            (row["arm"], row["origin_index"]): row["forecast_artifact_sha256"]
            for row in audit["records"]
        }
        for audit in audits.values()
    ]
    if forecasts[0] != forecasts[1]:
        raise ValueError("repeated experiment predictions are not byte-identical.")
    if (
        audits["primary"]["repository"]["source_hashes"]
        != audits["repeat"]["repository"]["source_hashes"]
    ):
        raise ValueError("repeated experiment runtime sources differ.")
    return {
        "files_verified": len(members),
        "runs": results,
        "repeat_byte_identical_forecasts": len(forecasts[0]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--official-fev", action="store_true")
    parser.add_argument("--verify-source", action="store_true")
    args = parser.parse_args()
    result = verify_bundle(
        args.bundle, official=args.official_fev, verify_source=args.verify_source
    )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
