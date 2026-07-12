import numpy as np
import pytest

import tsfm_lab.adapters.toto2 as toto2_module
from tsfm_lab.adapters.toto2 import (
    TOTO2_SOURCE_QUANTILES,
    Toto2Forecaster,
    _normalize_toto2_knots,
    _toto2_quantiles_to_arrays,
    _align_context_to_patch_multiple,
    _validate_verified_dtype,
    _validate_toto2_model_quantiles,
    _validate_toto2_requested_quantiles,
)
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import CrossFeatureSemantics, InputLayout, UncertaintySource


def test_toto2_converter_shapes_and_median():
    F = 3
    H = 5

    raw = np.zeros((9, 1, F, H), dtype=np.float32)
    raw[0, 0] = 1.0
    raw[4, 0] = 10.0
    raw[8, 0] = 20.0

    mean, quantiles = _toto2_quantiles_to_arrays(
        raw_quantiles=raw,
        requested_quantiles=[0.1, 0.5, 0.9],
        pred_len=H,
    )

    assert mean.shape == (H, F)
    assert quantiles.shape == (3, H, F)

    assert np.all(mean == 10.0)
    assert np.all(quantiles[0] == 1.0)
    assert np.all(quantiles[1] == 10.0)
    assert np.all(quantiles[2] == 20.0)


def test_toto2_converter_rejects_unsupported_quantiles():
    with pytest.raises(ValueError, match="Unsupported"):
        _validate_toto2_requested_quantiles([0.05, 0.5, 0.95])


def test_toto2_converter_rejects_wrong_rank():
    raw = np.zeros((9, 1, 3), dtype=np.float32)

    with pytest.raises(ValueError, match="4D"):
        _toto2_quantiles_to_arrays(
            raw_quantiles=raw,
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=3,
        )


def test_toto2_converter_rejects_wrong_source_quantile_dim():
    raw = np.zeros((8, 1, 3, 5), dtype=np.float32)

    with pytest.raises(ValueError, match="source quantile"):
        _toto2_quantiles_to_arrays(
            raw_quantiles=raw,
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
        )


def test_toto2_converter_rejects_batch_not_one():
    raw = np.zeros((9, 2, 3, 5), dtype=np.float32)

    with pytest.raises(ValueError, match="batch size 1"):
        _toto2_quantiles_to_arrays(
            raw_quantiles=raw,
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
        )


def test_toto2_converter_rejects_short_horizon():
    raw = np.zeros((9, 1, 3, 4), dtype=np.float32)

    with pytest.raises(ValueError, match="shorter than pred_len"):
        _toto2_quantiles_to_arrays(
            raw_quantiles=raw,
            requested_quantiles=[0.1, 0.5, 0.9],
            pred_len=5,
        )


def test_toto2_converter_rejects_nonfinite_output():
    raw = np.zeros((9, 1, 3, 5), dtype=np.float32)
    raw[4, 0, 0, 0] = np.nan

    with pytest.raises(ValueError, match="NaN or Inf"):
        _toto2_quantiles_to_arrays(
            raw_quantiles=raw,
            requested_quantiles=[0.5],
            pred_len=5,
        )


def test_toto2_source_quantiles_are_expected():
    assert TOTO2_SOURCE_QUANTILES == [
        0.1,
        0.2,
        0.3,
        0.4,
        0.5,
        0.6,
        0.7,
        0.8,
        0.9,
    ]


def test_toto2_model_quantile_validation_accepts_expected_knots():
    class FakeOutputHead:
        knots = TOTO2_SOURCE_QUANTILES

    class FakeModelForKnots:
        output_head = FakeOutputHead()

    _validate_toto2_model_quantiles(FakeModelForKnots())


def test_toto2_model_quantile_validation_rejects_missing_knots():
    class FakeModelWithoutKnots:
        output_head = object()

    with pytest.raises(RuntimeError, match="output_head.knots"):
        _validate_toto2_model_quantiles(FakeModelWithoutKnots())


def test_toto2_model_quantile_validation_rejects_mismatched_knots():
    class FakeBadOutputHead:
        knots = [0.05, 0.1, 0.2]

    class FakeBadModelForKnots:
        output_head = FakeBadOutputHead()

    with pytest.raises(RuntimeError, match="output_head.knots"):
        _validate_toto2_model_quantiles(FakeBadModelForKnots())


def test_toto2_normalize_knots_handles_tensor_like_values():
    class FakeTensorLike:
        def detach(self):
            return self

        def cpu(self):
            return self

        def float(self):
            return self

        def numpy(self):
            return np.asarray([0.100000001, 0.5], dtype=np.float32)

    assert _normalize_toto2_knots(FakeTensorLike()) == [0.1, 0.5]


def test_toto2_context_alignment_trim_left_uses_recent_history():
    X = np.arange(35 * 2, dtype=np.float32).reshape(35, 2)

    trimmed, usable_len, dropped = _align_context_to_patch_multiple(
        X, policy="trim_left"
    )

    assert usable_len == 32
    assert trimmed.shape == (32, 2)
    assert dropped == 3
    np.testing.assert_allclose(trimmed, X[-32:])


def test_toto2_context_alignment_rejects_too_short_context():
    X = np.ones((31, 2), dtype=np.float32)

    with pytest.raises(ValueError, match="at least one full context patch"):
        _align_context_to_patch_multiple(X)


def test_toto2_context_alignment_strict_rejects_unaligned_context():
    X = np.ones((35, 2), dtype=np.float32)

    with pytest.raises(ValueError, match="not divisible"):
        _align_context_to_patch_multiple(X, policy="strict")


def test_toto2_context_alignment_rejects_unknown_policy():
    X = np.ones((32, 2), dtype=np.float32)

    with pytest.raises(ValueError, match="context_alignment_policy"):
        _align_context_to_patch_multiple(X, policy="guess")


def test_toto2_low_precision_is_not_claimed_without_runtime_evidence():
    with pytest.raises(NotImplementedError, match="not runtime-verified"):
        _validate_verified_dtype("float16")



class FakeTensor:
    def __init__(self, value):
        self.value = np.asarray(value)

    def unsqueeze(self, axis):
        return FakeTensor(np.expand_dims(self.value, axis=axis))

    def detach(self):
        return self

    def cpu(self):
        return self

    def float(self):
        return self

    def numpy(self):
        return np.asarray(self.value, dtype=np.float32)


class FakeNoGrad:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc, traceback):
        return False


class FakeCuda:
    @staticmethod
    def is_available():
        return False


class FakeTorch:
    float32 = np.float32
    bfloat16 = np.float32
    float16 = np.float32
    bool = np.bool_
    long = np.int64
    cuda = FakeCuda()

    @staticmethod
    def as_tensor(value, dtype=None, device=None):
        return FakeTensor(np.asarray(value, dtype=dtype))

    @staticmethod
    def ones_like(value, dtype=None):
        return FakeTensor(np.ones_like(value.value, dtype=dtype))

    @staticmethod
    def zeros(shape, dtype=None, device=None):
        return FakeTensor(np.zeros(shape, dtype=dtype))

    @staticmethod
    def no_grad():
        return FakeNoGrad()


class FakeToto2Model:
    last_loading_kwargs = None

    @classmethod
    def from_pretrained(cls, model_id, **kwargs):
        cls.last_loading_kwargs = kwargs
        return cls(model_id=model_id, loading_kwargs=kwargs)

    def __init__(self, model_id, loading_kwargs):
        self.model_id = model_id
        self.loading_kwargs = loading_kwargs
        self.config = type("FakeConfig", (), {"patch_size": 32})()
        self.output_head = type("FakeOutputHead", (), {"knots": TOTO2_SOURCE_QUANTILES})()

    def to(self, device):
        self.device = device
        return self

    def eval(self):
        return self

    def forecast(self, inputs, *, horizon, decode_block_size, has_missing_values):
        target = inputs["target"].value
        feature_count = target.shape[1]
        raw = np.zeros((9, 1, feature_count, horizon), dtype=np.float32)
        raw[0, 0] = 1.0
        raw[4, 0] = 10.0
        raw[8, 0] = 20.0
        return FakeTensor(raw)


def test_toto2_adapter_forecast_semantics(monkeypatch):
    monkeypatch.setattr(
        toto2_module,
        "_lazy_import_toto2",
        lambda: (FakeTorch, FakeToto2Model),
    )

    forecaster = Toto2Forecaster(
        model_id="dummy-toto2", context_alignment_policy="trim_left"
    )
    result = forecaster.forecast(
        X=np.ones((35, 3), dtype=np.float32),
        quantiles=[0.1, 0.5, 0.9],
        pred_len=4,
    )

    assert result.point.shape == (4, 3)
    assert result.quantiles.shape == (3, 4, 3)
    assert result.point_kind is PointKind.Q0_5_MEDIAN
    assert result.metadata["input_contract"] == "X[T,F] -> target[1,F,T]"
    assert result.semantics.input_layout is InputLayout.JOINT_MATRIX
    assert result.semantics.cross_feature_semantics is CrossFeatureSemantics.LEARNED_JOINT
    assert result.semantics.uncertainty_source is UncertaintySource.NATIVE_QUANTILES
    assert result.semantics.uses_future_covariates is False
    assert result.metadata["model_family"] == "toto2"
    assert result.metadata["current_adapter_variant"] == "joint_tensor_native_quantiles"
    assert result.metadata["raw_output_shape"] == [9, 1, 3, 4]
    assert result.metadata["context_patch_size"] == 32
    assert result.metadata["original_context_len"] == 35
    assert result.metadata["effective_context_len"] == 32
    assert result.metadata["dropped_context_rows"] == 3
    assert result.metadata["context_alignment_policy"] == "trim_left"
    assert result.metadata["has_missing_values"] is False
    assert FakeToto2Model.last_loading_kwargs == {"map_location": "cpu"}
