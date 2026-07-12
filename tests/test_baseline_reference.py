from pathlib import Path

from tsfm_lab.benchmark.reference import load_reference_results


def test_reference_includes_non_trained_baseline_controls_and_files():
    payload = load_reference_results(Path("results/fake_holdout_reference.json"))
    model_names = [item["model_name"] for item in payload["results"]]

    assert model_names[:3] == ["last_value", "seasonal_naive", "moving_average"]

    for item in payload["results"][:3]:
        result_file = Path(item["result_file"])
        text = result_file.read_text(encoding="utf-8")

        assert result_file.exists()
        assert item["model_id"] in text
        for value in item["forecast_semantics"].values():
            assert str(value) in text
        assert item["point_kind"] in text
