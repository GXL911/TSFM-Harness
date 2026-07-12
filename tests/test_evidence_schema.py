from copy import deepcopy

import pytest

from tsfm_lab.evidence.schema import validate_evidence_manifest


def make_manifest():
    return {
        "schema_version": 1,
        "evidence_kind": "backend_checkpoint_smoke",
        "model_name": "dummy",
        "model_id": "org/dummy",
        "created_at_utc": "2026-07-12T00:00:00Z",
        "repository": {"commit": "abc123", "dirty": False},
        "environment": {
            "python": "3.11.0",
            "platform": "linux",
            "packages": {"dummy": "1.0"},
            "device": "cpu",
            "dtype": "float32",
        },
        "request": {
            "context_shape": [64, 2],
            "horizon": 4,
            "quantiles": [0.1, 0.5, 0.9],
            "frequency": None,
            "adapter_kwargs": {},
        },
        "response": {
            "point_shape": [4, 2],
            "quantiles_shape": [3, 4, 2],
            "finite_outputs": True,
            "point_kind": "backend_mean",
            "forecast_semantics": {
                "input_layout": "feature_as_item",
                "cross_feature_semantics": "shared_model_independent",
                "uncertainty_source": "native_quantiles",
                "uses_future_covariates": False,
            },
            "metadata": {"backend": "dummy"},
        },
        "checks": {
            "real_package_import": "passed",
            "checkpoint_smoke": "passed",
            "clean_environment_reproduction": "not_run",
            "real_data_protocol": "not_run",
        },
        "elapsed_seconds": 1.5,
        "status": "passed",
    }


def test_evidence_manifest_accepts_specific_passing_claims():
    validate_evidence_manifest(make_manifest())


def test_evidence_manifest_rejects_shape_mismatch():
    manifest = make_manifest()
    manifest["response"]["point_shape"] = [5, 2]
    with pytest.raises(ValueError, match="point_shape"):
        validate_evidence_manifest(manifest)


def test_evidence_manifest_rejects_pass_without_checkpoint():
    manifest = make_manifest()
    manifest["checks"]["checkpoint_smoke"] = "not_run"
    with pytest.raises(ValueError, match="checkpoint_smoke=passed"):
        validate_evidence_manifest(manifest)


def test_failed_evidence_requires_error():
    manifest = deepcopy(make_manifest())
    manifest["status"] = "failed"
    manifest["checks"]["checkpoint_smoke"] = "failed"
    manifest["response"] = {}
    with pytest.raises(ValueError, match="response.error"):
        validate_evidence_manifest(manifest)


def test_evidence_manifest_rejects_invalid_semantics_enum():
    manifest = make_manifest()
    manifest["response"]["forecast_semantics"]["input_layout"] = "looks_joint"
    with pytest.raises(ValueError, match="semantic fields"):
        validate_evidence_manifest(manifest)


def test_passing_evidence_requires_model_id():
    manifest = make_manifest()
    manifest["model_id"] = None
    with pytest.raises(ValueError, match="model_id"):
        validate_evidence_manifest(manifest)
