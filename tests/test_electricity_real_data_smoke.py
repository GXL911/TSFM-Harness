from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from tsfm_lab.diagnostics.electricity_real_smoke import (
    DE_LU_REAL_DATA_SMOKE_CASES,
    ElectricityRealDataSmokeEvidence,
    ElectricityRealSmokeObservation,
    real_data_smoke_evidence_from_payload,
    validate_real_smoke_case_matrix,
)
from tsfm_lab.domains.electricity import electricity_dataset_freeze_manifest_from_payload

_MANIFEST_ROOT = (
    Path(__file__).resolve().parents[1] / "data_manifests" / "electricity" / "de_lu"
)
_EXPECTED_REAL_SMOKE_EVIDENCE_ID = (
    "sha256:cb8884a496d4244e944fcc8c0824dcbd6cf37e425b35b926dc243dc2948fddf1"
)


def _digest(seed: int) -> str:
    return f"{seed:064x}"


def _observations() -> tuple[ElectricityRealSmokeObservation, ...]:
    result = []
    counter = 10
    for case in DE_LU_REAL_DATA_SMOKE_CASES:
        for model_name in ("last_value", "seasonal_naive"):
            result.append(
                ElectricityRealSmokeObservation(
                    case_id=case.case_id,
                    model_name=model_name,
                    horizon=case.expected_horizon,
                    task_fingerprint=_digest(counter),
                    request_fingerprint=_digest(counter + 1),
                    job_id=_digest(counter + 2),
                    model_route_fingerprint=_digest(counter + 3),
                    forecast_artifact_sha256=_digest(counter + 4),
                    target_fingerprint=_digest(counter + 5),
                    evaluation_evidence_id=_digest(counter + 6),
                    metrics=(
                        ("mae", float(counter) / 10.0),
                        ("rmse", float(counter) / 5.0),
                    ),
                )
            )
            counter += 10
    return tuple(result)


def _evidence() -> ElectricityRealDataSmokeEvidence:
    freeze_sha = _digest(1)
    return ElectricityRealDataSmokeEvidence(
        freeze_id=f"sha256:{freeze_sha}",
        freeze_sha256=freeze_sha,
        partition_revisions=(
            ("h60", f"sha256:{_digest(2)}"),
            ("m15", f"sha256:{_digest(3)}"),
        ),
        cases=DE_LU_REAL_DATA_SMOKE_CASES,
        observations=_observations(),
    )


def test_a6_case_matrix_is_grounded_in_a1_market_calendar() -> None:
    validate_real_smoke_case_matrix()
    assert [(case.case_id, case.expected_horizon) for case in DE_LU_REAL_DATA_SMOKE_CASES] == [
        ("h60_normal", 24),
        ("h60_dst_long", 25),
        ("m15_normal", 96),
        ("m15_dst_long", 100),
        ("m15_dst_short", 92),
    ]
    assert {case.regime_id for case in DE_LU_REAL_DATA_SMOKE_CASES} == {
        "de_lu_sdac_h60",
        "de_lu_sdac_m15",
    }


def test_a6_evidence_requires_both_baselines_for_every_real_case() -> None:
    evidence = _evidence()
    assert len(evidence.observations) == 10
    assert evidence.evidence_id == f"sha256:{evidence.evidence_sha256}"

    with pytest.raises(ValueError, match="both baselines exactly once"):
        ElectricityRealDataSmokeEvidence(
            freeze_id=evidence.freeze_id,
            freeze_sha256=evidence.freeze_sha256,
            partition_revisions=evidence.partition_revisions,
            cases=evidence.cases,
            observations=evidence.observations[:-1],
        )


def test_a6_evidence_payload_round_trips_and_rejects_tampering() -> None:
    evidence = _evidence()
    payload = evidence.to_dict()
    parsed = real_data_smoke_evidence_from_payload(payload)
    assert parsed.to_dict() == payload

    tampered = deepcopy(payload)
    tampered["observations"][0]["metrics"]["mae"] += 1.0
    with pytest.raises(ValueError, match="evidence_sha256"):
        real_data_smoke_evidence_from_payload(tampered)


def test_a6_observation_rejects_wrong_metric_contract() -> None:
    with pytest.raises(ValueError, match="exactly mae and rmse"):
        ElectricityRealSmokeObservation(
            case_id="h60_normal",
            model_name="last_value",
            horizon=24,
            task_fingerprint=_digest(1),
            request_fingerprint=_digest(2),
            job_id=_digest(3),
            model_route_fingerprint=_digest(4),
            forecast_artifact_sha256=_digest(5),
            target_fingerprint=_digest(6),
            evaluation_evidence_id=_digest(7),
            metrics=(("mae", 1.0),),
        )


def test_committed_a6_real_data_evidence_is_bound_to_committed_a5_freeze() -> None:
    freeze_payload = json.loads(
        (_MANIFEST_ROOT / "dataset_freeze_v1.json").read_text(encoding="utf-8")
    )
    smoke_payload = json.loads(
        (_MANIFEST_ROOT / "real_data_smoke_v1.json").read_text(encoding="utf-8")
    )
    freeze = electricity_dataset_freeze_manifest_from_payload(freeze_payload)
    smoke = real_data_smoke_evidence_from_payload(smoke_payload)

    assert smoke.evidence_id == _EXPECTED_REAL_SMOKE_EVIDENCE_ID
    assert smoke.freeze_id == freeze.freeze_id
    assert smoke.freeze_sha256 == freeze.freeze_sha256
    assert dict(smoke.partition_revisions) == {
        partition.partition_id: partition.dataset_manifest.data_revision
        for partition in freeze.partitions
    }
    assert len(smoke.observations) == 10
    assert {(item.case_id, item.model_name) for item in smoke.observations} == {
        (case.case_id, model_name)
        for case in DE_LU_REAL_DATA_SMOKE_CASES
        for model_name in ("last_value", "seasonal_naive")
    }
