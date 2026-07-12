import importlib.util
from pathlib import Path


def load_script_module():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "run_fake_holdout.py"
    spec = importlib.util.spec_from_file_location("run_fake_holdout", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_parse_quantiles():
    module = load_script_module()
    qs = module.parse_quantiles("0.1,0.5,0.9")
    assert qs == [0.1, 0.5, 0.9]


def test_write_markdown_report(tmp_path):
    module = load_script_module()

    output_path = tmp_path / "report.md"

    module.write_markdown_report(
        output_path,
        model_name="chronos2",
        T=600,
        F=6,
        H=48,
        seed=42,
        quantiles=[0.1, 0.5, 0.9],
        scores={
            "mae": 0.1,
            "rmse": 0.2,
        },
        result_metadata={
            "backend": "autogluon",
            "model_id": "autogluon/chronos-2",
            "model_family": "chronos2",
            "current_adapter_variant": "autogluon_panel",
            "input_contract": "X[T,F] -> F item_id series",
            "point_kind": "backend_mean",
            "forecast_semantics": {
                "input_layout": "feature_as_item",
                "cross_feature_semantics": "shared_model_independent",
                "uncertainty_source": "native_quantiles",
                "uses_future_covariates": False,
            },
        },
    )

    text = output_path.read_text(encoding="utf-8")

    assert "chronos2" in text
    assert "mae: 0.100000" in text
    assert "rmse: 0.200000" in text
    assert "backend = autogluon" in text
    assert "model_id = autogluon/chronos-2" in text
    assert "input_contract = X[T,F] -> F item_id series" in text
    assert "input_layout = feature_as_item" in text
    assert "cross_feature_semantics = shared_model_independent" in text
    assert "uncertainty_source = native_quantiles" in text
    assert "point_kind = backend_mean" in text
