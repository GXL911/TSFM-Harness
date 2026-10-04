import numpy as np
import pytest

import tsfm_lab.adapters.chronos2_direct as chronos2_direct_module
from tsfm_lab.adapters.chronos2_direct import (
    Chronos2DirectForecaster,
    _chronos2_direct_outputs_to_arrays,
)
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import CrossFeatureSemantics, InputLayout, UncertaintySource


def test_chronos2_direct_converter_shapes():
    F, H, Q = 3, 5, 3
    raw_q = [np.zeros((F, H, Q), dtype=np.float32)]
    raw_m = [np.ones((F, H), dtype=np.float32)]

    mean, quantiles = _chronos2_direct_outputs_to_arrays(
        raw_quantiles=raw_q,
        raw_mean=raw_m,
        requested_quantiles=[0.1, 0.5, 0.9],
        pred_len=H,
        n_features=F,
    )

    assert mean.shape == (H, F)
    assert quantiles.shape == (Q, H, F)
    assert np.all(mean == 1.0)


def test_chronos2_direct_converter_transpose_values():
    F, H, Q = 2, 4, 3
    q0 = np.zeros((F, H, Q), dtype=np.float32)
    q0[0, :, 0] = 10
    q0[1, :, 2] = 90
    m0 = np.arange(F * H, dtype=np.float32).reshape(F, H)

    mean, quantiles = _chronos2_direct_outputs_to_arrays(
        raw_quantiles=[q0],
        raw_mean=[m0],
        requested_quantiles=[0.1, 0.5, 0.9],
        pred_len=H,
        n_features=F,
    )

    assert mean.shape == (H, F)
    assert mean[0, 0] == m0[0, 0]
    assert mean[0, 1] == m0[1, 0]
    assert np.all(quantiles[0, :, 0] == 10)
    assert np.all(quantiles[2, :, 1] == 90)


def test_chronos2_direct_converter_rejects_missing_quantiles():
    with pytest.raises(ValueError, match="exactly one quantile output"):
        _chronos2_direct_outputs_to_arrays(
            raw_quantiles=[],
            raw_mean=[np.ones((2, 5), dtype=np.float32)],
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
            n_features=2,
        )


def test_chronos2_direct_converter_rejects_wrong_quantile_rank():
    with pytest.raises(ValueError, match="shape \\[F,H,Q\\]"):
        _chronos2_direct_outputs_to_arrays(
            raw_quantiles=[np.zeros((2, 5), dtype=np.float32)],
            raw_mean=[np.ones((2, 5), dtype=np.float32)],
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
            n_features=2,
        )


def test_chronos2_direct_converter_rejects_wrong_mean_rank():
    with pytest.raises(ValueError, match="shape \\[F,H\\]"):
        _chronos2_direct_outputs_to_arrays(
            raw_quantiles=[np.zeros((2, 5, 3), dtype=np.float32)],
            raw_mean=[np.ones((2, 5, 1), dtype=np.float32)],
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
            n_features=2,
        )


def test_chronos2_direct_converter_rejects_wrong_feature_count():
    with pytest.raises(ValueError, match="Expected 3 features"):
        _chronos2_direct_outputs_to_arrays(
            raw_quantiles=[np.zeros((2, 5, 3), dtype=np.float32)],
            raw_mean=[np.ones((2, 5), dtype=np.float32)],
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
            n_features=3,
        )


def test_chronos2_direct_converter_rejects_short_horizon():
    with pytest.raises(ValueError, match="shorter than pred_len"):
        _chronos2_direct_outputs_to_arrays(
            raw_quantiles=[np.zeros((2, 4, 3), dtype=np.float32)],
            raw_mean=[np.ones((2, 4), dtype=np.float32)],
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
            n_features=2,
        )


def test_chronos2_direct_converter_rejects_wrong_quantile_count():
    with pytest.raises(ValueError, match="Expected 3 quantile channels"):
        _chronos2_direct_outputs_to_arrays(
            raw_quantiles=[np.zeros((2, 5, 2), dtype=np.float32)],
            raw_mean=[np.ones((2, 5), dtype=np.float32)],
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
            n_features=2,
        )


def test_chronos2_direct_converter_rejects_nonfinite_output():
    q0 = np.zeros((2, 5, 3), dtype=np.float32)
    q0[0, 0, 0] = np.nan

    with pytest.raises(ValueError, match="NaN or Inf"):
        _chronos2_direct_outputs_to_arrays(
            raw_quantiles=[q0],
            raw_mean=[np.ones((2, 5), dtype=np.float32)],
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
            n_features=2,
        )


class FakeChronos2Pipeline:
    last_from_pretrained = None
    last_predict_kwargs = None
    last_input = None

    @classmethod
    def from_pretrained(cls, model_id, device_map):
        cls.last_from_pretrained = {
            "model_id": model_id,
            "device_map": device_map,
        }
        return cls()

    def predict_quantiles(
        self,
        *,
        inputs,
        prediction_length,
        quantile_levels,
        batch_size,
    ):
        FakeChronos2Pipeline.last_predict_kwargs = {
            "prediction_length": prediction_length,
            "quantile_levels": list(quantile_levels),
            "batch_size": batch_size,
        }
        FakeChronos2Pipeline.last_input = inputs[0]

        F = inputs[0].shape[0]
        H = prediction_length
        Q = len(quantile_levels)
        raw_q = np.zeros((F, H, Q), dtype=np.float32)
        raw_q[0, :, 0] = 10.0
        raw_q[:, :, 1] = 5.0
        raw_q[-1, :, -1] = 90.0
        raw_m = np.ones((F, H), dtype=np.float32) * 5.0
        return [raw_q], [raw_m]


def test_chronos2_direct_adapter_forecast_semantics(monkeypatch):
    monkeypatch.setattr(
        chronos2_direct_module,
        "_lazy_import_chronos2",
        lambda: FakeChronos2Pipeline,
    )

    X = np.asfortranarray(np.arange(15, dtype=np.float32).reshape(5, 3))
    forecaster = Chronos2DirectForecaster(model_id="dummy-chronos2-direct")
    result = forecaster.forecast(
        X=X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=4,
    )

    assert result.point.shape == (4, 3)
    assert result.quantiles.shape == (3, 4, 3)
    assert result.point_kind is PointKind.Q0_5_MEDIAN
    assert result.metadata["input_contract"] == "X[T,F] -> inputs=[X.T.copy()]"
    assert result.semantics.input_layout is InputLayout.JOINT_MATRIX
    assert result.semantics.cross_feature_semantics is CrossFeatureSemantics.LEARNED_JOINT
    assert result.semantics.uncertainty_source is UncertaintySource.NATIVE_QUANTILES
    assert result.semantics.uses_future_covariates is False
    assert result.metadata["model_family"] == "chronos2"
    assert result.metadata["current_adapter_variant"] == "direct_tensor_joint_quantiles"
    assert result.metadata["raw_quantiles_shape"] == [3, 4, 3]
    assert result.metadata["raw_mean_shape"] == [3, 4]
    assert result.metadata["device_map"] == "cpu"
    assert result.metadata["batch_size"] == 256
    assert FakeChronos2Pipeline.last_from_pretrained == {
        "model_id": "dummy-chronos2-direct",
        "device_map": "cpu",
    }


def test_chronos2_direct_adapter_uses_writable_copy(monkeypatch):
    monkeypatch.setattr(
        chronos2_direct_module,
        "_lazy_import_chronos2",
        lambda: FakeChronos2Pipeline,
    )

    X = np.asfortranarray(np.arange(15, dtype=np.float32).reshape(5, 3))
    forecaster = Chronos2DirectForecaster()
    forecaster.forecast(
        X=X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=4,
    )

    assert FakeChronos2Pipeline.last_input.flags.writeable
