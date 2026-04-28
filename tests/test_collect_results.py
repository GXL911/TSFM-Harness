import importlib.util
import json
import shutil
from pathlib import Path


def load_collect_results_module():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "collect_results.py"
    spec = importlib.util.spec_from_file_location("collect_results", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_generate_summary_contains_models():
    module = load_collect_results_module()

    payload = {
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
                "result_file": "results/dummy.md",
            }
        ],
        "interpretation_policy": [
            "This is a test.",
        ],
    }

    text = module.generate_summary(payload)

    assert "Dummy" in text
    assert "DummyBackend" in text
    assert "feature_as_item_univariate" in text
    assert "1.000000" in text
    assert "results/dummy.md" in text


def test_collect_results_script_writes_markdown():
    module = load_collect_results_module()

    payload = {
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
        "results": [],
        "interpretation_policy": [],
    }

    test_dir = Path(__file__).resolve().parents[1] / ".test_tmp" / "collect_results_test"
    shutil.rmtree(test_dir, ignore_errors=True)
    test_dir.mkdir(parents=True, exist_ok=True)

    input_path = test_dir / "reference.json"
    output_path = test_dir / "summary.md"

    input_path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = module.load_reference_results(input_path)
    summary = module.generate_summary(loaded)
    output_path.write_text(summary, encoding="utf-8")

    assert output_path.exists()
    assert "Fake Holdout Reference Summary" in output_path.read_text(encoding="utf-8")

    shutil.rmtree(test_dir, ignore_errors=True)
