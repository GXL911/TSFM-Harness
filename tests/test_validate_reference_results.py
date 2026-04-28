import importlib.util
from pathlib import Path

import pytest


def load_validate_reference_results_module():
    script_path = (
        Path(__file__).resolve().parents[1] / "scripts" / "validate_reference_results.py"
    )
    spec = importlib.util.spec_from_file_location("validate_reference_results", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def make_payload(result_file: str = "results/dummy.md"):
    return {
        "benchmark_name": "fake_holdout",
        "input_contract": "X[T,F] -> ForecastResult(mean[H,F], quantiles[Q,H,F])",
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
                "adapter_input_mode": "feature_as_item_univariate",
                "model_family_capabilities": {
                    "native_multivariate": "no",
                    "covariates": "no",
                    "probabilistic": "quantile",
                    "current_adapter_uses_family_capability": {
                        "native_multivariate": False,
                        "covariates": False,
                    },
                    "notes": "Dummy test backend.",
                },
                "metrics": {
                    "mae": 1.0,
                    "rmse": 2.0,
                    "mean_pinball_loss": 0.5,
                    "coverage_80": 0.75,
                    "width_80": 3.0,
                },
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
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")

    module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_duplicate_model_name():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    payload["results"].append(dict(payload["results"][0]))

    with pytest.raises(ValueError, match="Duplicate model_name"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_missing_metric():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    del payload["results"][0]["metrics"]["mae"]

    with pytest.raises(ValueError, match="missing required fields"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_bad_adapter_input_mode():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    payload["results"][0]["adapter_input_mode"] = "bad_mode"

    with pytest.raises(ValueError, match="adapter_input_mode"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_missing_capabilities():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    del payload["results"][0]["model_family_capabilities"]

    with pytest.raises(ValueError, match="missing required fields"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_missing_capability_flag():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    uses = payload["results"][0]["model_family_capabilities"][
        "current_adapter_uses_family_capability"
    ]
    del uses["covariates"]

    with pytest.raises(ValueError, match="missing 'covariates'"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_non_bool_capability_flag():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    payload["results"][0]["model_family_capabilities"][
        "current_adapter_uses_family_capability"
    ]["covariates"] = "false"

    with pytest.raises(ValueError, match="must be bool"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_bad_coverage_range():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    payload["results"][0]["metrics"]["coverage_80"] = 1.5

    with pytest.raises(ValueError, match="coverage_80 must be in \\[0, 1\\]"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_negative_metric():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    payload["results"][0]["metrics"]["mae"] = -1.0

    with pytest.raises(ValueError, match="mae must be non-negative"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_reference_payload_rejects_missing_result_file():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="results/does_not_exist.md")

    with pytest.raises(ValueError, match="result_file does not exist"):
        module.validate_reference_payload(payload, repo_root=Path(__file__).resolve().parents[1])


def test_validate_summary_is_current_rejects_stale_summary():
    module = load_validate_reference_results_module()
    payload = make_payload(result_file="README.md")
    summary_path = Path(__file__).resolve().parents[1] / ".test_tmp" / "stale_summary.md"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("stale", encoding="utf-8")

    with pytest.raises(ValueError, match="out of date"):
        module.validate_summary_is_current(payload=payload, summary_path=summary_path)

    summary_path.unlink(missing_ok=True)
