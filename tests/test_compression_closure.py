from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from tsfm_lab.core.forecast_artifact import (
    forecast_artifact_sha256,
    forecast_result_artifact_bytes,
    forecast_result_from_artifact_bytes,
)
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)

EXPECTED_FORECAST_ARTIFACT = (
    b'{"feature_names":["y"],"metadata":{"backend":"fixture"},'
    b'"model_name":"fixture","point":{"dtype":"float64","values":[[1.0]]},'
    b'"point_kind":"q0.5_median","quantile_levels":[0.1,0.5,0.9],'
    b'"quantiles":{"dtype":"float64","values":[[[0.5]],[[1.0]],[[1.5]]]},'
    b'"schema_version":1,"semantics":{"cross_feature_semantics":"rule_independent",'
    b'"input_layout":"joint_matrix","uncertainty_source":"native_quantiles",'
    b'"uses_future_covariates":false}}'
)
EXPECTED_FORECAST_ARTIFACT_SHA256 = (
    "0ea4ecdd79066c35b94611b4c899bdbb770f18f50c2f67776be4b5d674b5a670"
)


def _fixture_result() -> ForecastResult:
    return ForecastResult(
        point=np.asarray([[1.0]], dtype=np.float64),
        quantiles=np.asarray([[[0.5]], [[1.0]], [[1.5]]], dtype=np.float64),
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="fixture",
        feature_names=["y"],
        point_kind=PointKind.Q0_5_MEDIAN,
        semantics=ForecastSemantics(
            input_layout=InputLayout.JOINT_MATRIX,
            cross_feature_semantics=CrossFeatureSemantics.RULE_INDEPENDENT,
            uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
            uses_future_covariates=False,
        ),
        metadata={"backend": "fixture"},
    )


def test_forecast_artifact_keeps_frozen_canonical_bytes_and_digest():
    data = forecast_result_artifact_bytes(_fixture_result())

    assert data == EXPECTED_FORECAST_ARTIFACT
    assert forecast_artifact_sha256(data) == EXPECTED_FORECAST_ARTIFACT_SHA256

    restored = forecast_result_from_artifact_bytes(data)
    assert restored.feature_names == ["y"]
    assert restored.model_name == "fixture"
    assert np.array_equal(restored.point, np.asarray([[1.0]], dtype=np.float64))


def test_truth_registry_names_current_canonical_owners_and_boundaries():
    repository_root = Path(__file__).resolve().parents[1]
    registry_path = repository_root / "docs" / "architecture_truth_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))

    assert registry["schema_version"] == 2

    truths = {item["id"]: item for item in registry["truths"]}
    assert truths["forecast_artifact_truth"]["owner"] == "tsfm_lab.core.forecast_artifact"

    noncanonical = {
        item["category"]: item for item in registry["noncanonical_systems"]
    }
    assert noncanonical["synthetic_diagnostics"]["canonical_owner"] == (
        "src/tsfm_lab/diagnostics/fake_holdout.py"
    )
    assert noncanonical["backend_verification"]["canonical_owner"] == (
        "src/tsfm_lab/verification/backend_smoke.py"
    )

    for relative_path in (
        "src/tsfm_lab/core/forecast_artifact.py",
        noncanonical["synthetic_diagnostics"]["canonical_owner"],
        noncanonical["backend_verification"]["canonical_owner"],
    ):
        assert (repository_root / relative_path).is_file()

    forbidden = set(registry["dependency_constraints_after_c2"]["forbidden"])
    assert "execution -> benchmark" in forbidden
    assert "execution -> evaluation" in forbidden

    assert registry["public_surface_policy"]["compatibility_rule"] == (
        "temporary compatibility attributes may remain without membership in package __all__"
    )
