import builtins

import numpy as np
import pytest

from tsfm_lab.adapters.timesfm_transformers import (
    DEFAULT_TIMESFM_QUANTILES,
    TimesFMTransformersForecaster,
    _convert_timesfm_outputs_to_result,
    _validate_timesfm_quantiles,
)
from tsfm_lab.core.point import PointKind


def test_timesfm_quantiles_accept_supported_values():
    qs = _validate_timesfm_quantiles(
        requested_quantiles=[0.9, 0.1, 0.5],
        source_quantiles=DEFAULT_TIMESFM_QUANTILES,
    )
    assert qs == [0.1, 0.5, 0.9]


def test_timesfm_quantiles_reject_unsupported_values():
    with pytest.raises(ValueError, match="Unsupported requested quantiles"):
        _validate_timesfm_quantiles(
            requested_quantiles=[0.05, 0.5, 0.95],
            source_quantiles=DEFAULT_TIMESFM_QUANTILES,
        )


def test_convert_timesfm_outputs_with_point_plus_quantile_channels():
    F = 3
    H = 4
    L = 6
    source_quantiles = DEFAULT_TIMESFM_QUANTILES

    mean_predictions = np.ones((F, L), dtype=np.float32)

    full_predictions = np.zeros((F, L, len(source_quantiles) + 1), dtype=np.float32)
    for i in range(len(source_quantiles) + 1):
        full_predictions[:, :, i] = i

    result = _convert_timesfm_outputs_to_result(
        mean_predictions=mean_predictions,
        full_predictions=full_predictions,
        requested_quantiles=[0.1, 0.5, 0.9],
        source_quantiles=source_quantiles,
        pred_len=H,
        feature_names=["a", "b", "c"],
        model_name="timesfm",
        model_id="dummy",
    )

    assert result.point.shape == (H, F)
    assert result.quantiles.shape == (3, H, F)
    assert result.quantile_levels == [0.1, 0.5, 0.9]
    assert result.point_kind is PointKind.BACKEND_MEAN

    assert np.all(result.quantiles[0] == 1)
    assert np.all(result.quantiles[1] == 5)
    assert np.all(result.quantiles[2] == 9)


def test_convert_timesfm_outputs_with_quantile_only_channels():
    F = 2
    H = 4
    L = 6
    source_quantiles = DEFAULT_TIMESFM_QUANTILES

    mean_predictions = np.ones((F, L), dtype=np.float32)

    full_predictions = np.zeros((F, L, len(source_quantiles)), dtype=np.float32)
    for i in range(len(source_quantiles)):
        full_predictions[:, :, i] = i

    result = _convert_timesfm_outputs_to_result(
        mean_predictions=mean_predictions,
        full_predictions=full_predictions,
        requested_quantiles=[0.1, 0.5, 0.9],
        source_quantiles=source_quantiles,
        pred_len=H,
        feature_names=["a", "b"],
        model_name="timesfm",
        model_id="dummy",
    )

    assert result.point.shape == (H, F)
    assert result.quantiles.shape == (3, H, F)

    assert np.all(result.quantiles[0] == 0)
    assert np.all(result.quantiles[1] == 4)
    assert np.all(result.quantiles[2] == 8)


def test_convert_timesfm_outputs_rejects_short_horizon():
    mean_predictions = np.ones((2, 3), dtype=np.float32)
    full_predictions = np.ones((2, 3, 10), dtype=np.float32)

    with pytest.raises(ValueError, match="pred_len=4"):
        _convert_timesfm_outputs_to_result(
            mean_predictions=mean_predictions,
            full_predictions=full_predictions,
            requested_quantiles=[0.1, 0.5, 0.9],
            source_quantiles=DEFAULT_TIMESFM_QUANTILES,
            pred_len=4,
            feature_names=["a", "b"],
            model_name="timesfm",
            model_id="dummy",
        )


def test_convert_timesfm_outputs_rejects_unexpected_channel_count():
    mean_predictions = np.ones((2, 4), dtype=np.float32)
    full_predictions = np.ones((2, 4, 3), dtype=np.float32)

    with pytest.raises(ValueError, match="Unexpected TimesFM full_predictions channel count"):
        _convert_timesfm_outputs_to_result(
            mean_predictions=mean_predictions,
            full_predictions=full_predictions,
            requested_quantiles=[0.1],
            source_quantiles=DEFAULT_TIMESFM_QUANTILES,
            pred_len=4,
            feature_names=["a", "b"],
            model_name="timesfm",
            model_id="dummy",
        )


def test_timesfm_import_dependencies_rejects_old_transformers(monkeypatch):
    original_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "transformers" and "TimesFm2_5ModelForPrediction" in fromlist:
            raise ImportError("missing TimesFm2_5ModelForPrediction for test")
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ImportError, match="Do not use `TimesFmModelForPrediction`"):
        TimesFMTransformersForecaster._import_dependencies()


def test_timesfm_validate_loaded_model_rejects_wrong_class():
    class Config:
        model_type = "timesfm2_5"

    class WrongModel:
        config = Config()

    with pytest.raises(RuntimeError, match="Expected TimesFm2_5ModelForPrediction"):
        TimesFMTransformersForecaster._validate_loaded_model(WrongModel(), {"missing_keys": []})


def test_timesfm_validate_loaded_model_rejects_missing_keys():
    TimesFm2_5ModelForPrediction = type(
        "TimesFm2_5ModelForPrediction",
        (),
        {"config": type("Config", (), {"model_type": "timesfm2_5"})()},
    )

    with pytest.raises(RuntimeError, match="Missing keys count=1"):
        TimesFMTransformersForecaster._validate_loaded_model(
            TimesFm2_5ModelForPrediction(),
            {"missing_keys": ["decoder.weight"]},
        )


def test_timesfm_validate_loaded_model_rejects_mismatched_keys():
    TimesFm2_5ModelForPrediction = type(
        "TimesFm2_5ModelForPrediction",
        (),
        {"config": type("Config", (), {"model_type": "timesfm2_5"})()},
    )

    with pytest.raises(RuntimeError, match="Mismatched keys count=1"):
        TimesFMTransformersForecaster._validate_loaded_model(
            TimesFm2_5ModelForPrediction(),
            {"missing_keys": [], "mismatched_keys": [("decoder.weight", "bad shape")]},
        )
