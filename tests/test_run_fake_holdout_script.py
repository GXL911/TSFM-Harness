import importlib.util
import shutil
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


def test_write_markdown_report():
    module = load_script_module()

    tmp_dir = Path(".test_tmp")
    output_path = tmp_dir / "report.md"

    tmp_dir.mkdir(parents=True, exist_ok=True)

    try:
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
                "model_family": "chronos2",
                "current_adapter_variant": "autogluon_panel",
                "adapter_input_mode": "feature_as_item_univariate",
                "input_contract": "X[T,F] -> F item_id series",
                "native_multivariate_mode": False,
                "uses_future_covariates": False,
            },
        )

        text = output_path.read_text(encoding="utf-8")

        assert "chronos2" in text
        assert "mae: 0.100000" in text
        assert "rmse: 0.200000" in text
        assert "adapter_input_mode = feature_as_item_univariate" in text
        assert "input_contract = X[T,F] -> F item_id series" in text
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
