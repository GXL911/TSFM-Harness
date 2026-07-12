from pathlib import Path

import pytest

from tsfm_lab.benchmark import reference as reference_module


REPO_ROOT = Path(__file__).resolve().parents[1]


def make_payload(result_file: str = "results/dummy.md"):
    return {
        "benchmark_name": "fake_holdout",
        "input_contract": (
            "X[T,F] -> ForecastResult(point[H,F], quantiles[Q,H,F])"
        ),
        "setup": {
            "T_full": 100,
            "F": 2,
            "H": 10,
            "seed": 42,
            "quantiles": [0.1, 0.5, 0.9],
            "split": {
                "X_context": "X_full[:-H]",
                "Y_true": "X_full[-H:]",
            },
        },
        "results": [
            {
                "model_name": "dummy",
                "display_name": "Dummy",
                "backend": "DummyBackend",
                "environment": "dummy-env",
                "forecast_semantics": {
                    "input_layout": "feature_as_item",
                    "cross_feature_semantics": "shared_model_independent",
                    "uncertainty_source": "native_quantiles",
                    "uses_future_covariates": False,
                },
                "notes": "Dummy test backend.",
                "metrics": {
                    "mae": 1.0,
                    "rmse": 2.0,
                    "mean_pinball_loss": 0.5,
                    "coverage_80": 0.75,
                    "width_80": 3.0,
                },
                "point_kind": "backend_mean",
                "validated_versions": {
                    "dummy-package": "0.1.0",
                },
                "result_file": result_file,
                "status": "validated",
            }
        ],
        "interpretation_policy": [
            "This is a test.",
        ],
    }


def test_validate_reference_payload_accepts_valid_payload():
    payload = make_payload(result_file="README.md")

    reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_duplicate_model_name():
    payload = make_payload(result_file="README.md")
    payload["results"].append(dict(payload["results"][0]))

    with pytest.raises(ValueError, match="Duplicate model_name"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_missing_metric():
    payload = make_payload(result_file="README.md")
    del payload["results"][0]["metrics"]["mae"]

    with pytest.raises(ValueError, match="missing required fields"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_bad_input_layout():
    payload = make_payload(result_file="README.md")
    payload["results"][0]["forecast_semantics"]["input_layout"] = "bad_mode"

    with pytest.raises(ValueError, match="forecast_semantics"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_missing_forecast_semantics():
    payload = make_payload(result_file="README.md")
    del payload["results"][0]["forecast_semantics"]

    with pytest.raises(ValueError, match="missing required fields"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_missing_semantics_field():
    payload = make_payload(result_file="README.md")
    del payload["results"][0]["forecast_semantics"]["uncertainty_source"]

    with pytest.raises(ValueError, match="missing required fields"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_non_bool_future_covariate_flag():
    payload = make_payload(result_file="README.md")
    payload["results"][0]["forecast_semantics"]["uses_future_covariates"] = "false"

    with pytest.raises(ValueError, match="forecast_semantics"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_bad_coverage_range():
    payload = make_payload(result_file="README.md")
    payload["results"][0]["metrics"]["coverage_80"] = 1.5

    with pytest.raises(ValueError, match="coverage_80 must be in \\[0, 1\\]"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_negative_metric():
    payload = make_payload(result_file="README.md")
    payload["results"][0]["metrics"]["mae"] = -1.0

    with pytest.raises(ValueError, match="mae must be non-negative"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_reference_payload_rejects_missing_result_file():
    payload = make_payload(result_file="results/does_not_exist.md")

    with pytest.raises(ValueError, match="result_file does not exist"):
        reference_module.validate_reference_payload(payload, repo_root=REPO_ROOT)


def test_validate_summary_is_current_rejects_stale_summary():
    payload = make_payload(result_file="README.md")
    summary_path = REPO_ROOT / ".test_tmp" / "stale_summary.md"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("stale", encoding="utf-8")

    with pytest.raises(ValueError, match="out of date"):
        reference_module.validate_summary_is_current(payload=payload, summary_path=summary_path)

    summary_path.unlink(missing_ok=True)
