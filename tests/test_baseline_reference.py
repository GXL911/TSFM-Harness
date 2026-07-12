from pathlib import Path

from tsfm_lab.benchmark.reference import load_reference_results


def test_reference_starts_with_non_trained_baseline_controls():
    payload = load_reference_results(Path("results/fake_holdout_reference.json"))
    model_names = [item["model_name"] for item in payload["results"]]
    assert model_names[:3] == ["last_value", "seasonal_naive", "moving_average"]

    for item in payload["results"][:3]:
        semantics = item["forecast_semantics"]
        assert semantics["input_layout"] == "joint_matrix"
        assert semantics["cross_feature_semantics"] == "rule_independent"
        assert semantics["uncertainty_source"] == "empirical_residual_quantiles"
        assert "result_file" not in item
        assert "status" not in item
