import pytest

from tsfm_lab.core.registry import get_forecaster


def test_public_import_does_not_require_autogluon():
    import tsfm_lab

    assert hasattr(tsfm_lab, "make_fake_X")
    assert hasattr(tsfm_lab, "forecast_zero_shot")
    assert hasattr(tsfm_lab, "forecast_values")


def test_unknown_model_name_raises():
    with pytest.raises(ValueError):
        get_forecaster("unknown_model")
