from pathlib import Path

import pytest

from tsfm_lab.benchmark import reference as reference_module


def make_payload():
    return {
        "artifact_kind": "synthetic_diagnostic_reference",
        "benchmark_name": "fake_holdout",
        "input_contract": "X[L,F] -> ForecastResult(point[H,F], quantiles[Q,H,F])",
        "setup": {
            "T_full": 100,
            "F": 2,
            "H": 10,
            "seed": 42,
            "quantiles": [0.1, 0.5, 0.9],
            "split": {"X_context": "X_full[:-H]", "Y_true": "X_full[-H:]"},
        },
        "results": [
            {
                "model_name": "dummy",
                "display_name": "Dummy",
                "backend": "DummyBackend",
                "environment": "historical-dummy-label",
                "forecast_semantics": {
                    "input_layout": "feature_as_item",
                    "cross_feature_semantics": "shared_model_independent",
                    "uncertainty_source": "native_quantiles",
                    "uses_future_covariates": False,
                },
                "metrics": {
                    "mae": 1.0,
                    "rmse": 2.0,
                    "mean_pinball_loss": 0.5,
                    "coverage_80": 0.75,
                    "width_80": 3.0,
                },
                "point_kind": "backend_mean",
                "notes": "Dummy route.",
            }
        ],
        "interpretation_policy": ["This is a test."],
    }


def test_validate_reference_payload_accepts_valid_payload():
    reference_module.validate_reference_payload(make_payload())


def test_validate_reference_payload_rejects_wrong_artifact_kind():
    payload = make_payload()
    payload["artifact_kind"] = "benchmark_result"
    with pytest.raises(ValueError, match="artifact_kind"):
        reference_module.validate_reference_payload(payload)


def test_validate_reference_payload_rejects_duplicate_model_name():
    payload = make_payload()
    payload["results"].append(dict(payload["results"][0]))
    with pytest.raises(ValueError, match="Duplicate model_name"):
        reference_module.validate_reference_payload(payload)


def test_validate_reference_payload_rejects_invalid_holdout_setup():
    payload = make_payload()
    payload["setup"]["T_full"] = 10
    with pytest.raises(ValueError, match="greater than setup.H"):
        reference_module.validate_reference_payload(payload)


def test_validate_reference_payload_rejects_missing_metric():
    payload = make_payload()
    del payload["results"][0]["metrics"]["mae"]
    with pytest.raises(ValueError, match="missing required fields"):
        reference_module.validate_reference_payload(payload)


def test_validate_reference_payload_rejects_bad_input_layout():
    payload = make_payload()
    payload["results"][0]["forecast_semantics"]["input_layout"] = "bad_mode"
    with pytest.raises(ValueError, match="forecast_semantics"):
        reference_module.validate_reference_payload(payload)


def test_validate_reference_payload_rejects_non_bool_future_covariate_flag():
    payload = make_payload()
    payload["results"][0]["forecast_semantics"]["uses_future_covariates"] = "false"
    with pytest.raises(ValueError, match="forecast_semantics"):
        reference_module.validate_reference_payload(payload)


def test_validate_reference_payload_rejects_bad_coverage_range():
    payload = make_payload()
    payload["results"][0]["metrics"]["coverage_80"] = 1.5
    with pytest.raises(ValueError, match="coverage_80 must be in \\[0, 1\\]"):
        reference_module.validate_reference_payload(payload)


def test_validate_summary_is_current_rejects_stale_summary(tmp_path: Path):
    summary_path = tmp_path / "stale.md"
    summary_path.write_text("stale", encoding="utf-8")
    with pytest.raises(ValueError, match="out of date"):
        reference_module.validate_summary_is_current(
            payload=make_payload(), summary_path=summary_path
        )
