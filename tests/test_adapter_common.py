import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters._common import build_adapter_result, prepare_forecast_input
from tsfm_lab.core.input_modes import FEATURE_AS_ITEM_UNIVARIATE
from tsfm_lab.core.point import PointKind


def test_prepare_forecast_input_normalizes_common_adapter_inputs():
    X = pd.DataFrame({"load": [1.0, 2.0, 3.0, 4.0], "price": [4.0, 3.0, 2.0, 1.0]})

    prepared = prepare_forecast_input(
        X,
        quantiles=[0.9, 0.1, 0.5],
        pred_len=2,
    )

    assert prepared.X.shape == (4, 2)
    assert prepared.X.dtype == np.float32
    assert prepared.feature_names == ["load", "price"]
    assert prepared.quantiles == [0.1, 0.5, 0.9]
    assert prepared.pred_len == 2


def test_build_adapter_result_adds_standard_metadata_and_validates_shapes():
    result = build_adapter_result(
        point=np.zeros((2, 1), dtype=np.float32),
        quantiles=np.zeros((1, 2, 1), dtype=np.float32),
        quantile_levels=[0.5],
        model_name="dummy",
        feature_names=["target"],
        point_kind=PointKind.BACKEND_MEAN,
        backend="dummy_backend",
        model_id="dummy/model",
        adapter_input_mode=FEATURE_AS_ITEM_UNIVARIATE,
        input_contract="X[T,F] -> F dummy series",
        uses_future_covariates=False,
        native_multivariate_mode=False,
        model_family="dummy_family",
        current_adapter_variant="dummy_variant",
        pred_len=2,
    )

    assert result.metadata["backend"] == "dummy_backend"
    assert result.metadata["adapter_input_mode"] == FEATURE_AS_ITEM_UNIVARIATE
    assert result.point_kind is PointKind.BACKEND_MEAN
    assert result.metadata["pred_len"] == 2


def test_build_adapter_result_rejects_invalid_result_shape():
    with pytest.raises(ValueError, match="point shape is inconsistent"):
        build_adapter_result(
            point=np.zeros((2, 2), dtype=np.float32),
            quantiles=np.zeros((1, 2, 1), dtype=np.float32),
            quantile_levels=[0.5],
            model_name="dummy",
            feature_names=["target"],
            point_kind=PointKind.BACKEND_MEAN,
            backend="dummy_backend",
            adapter_input_mode=FEATURE_AS_ITEM_UNIVARIATE,
            input_contract="X[T,F] -> F dummy series",
            uses_future_covariates=False,
            native_multivariate_mode=False,
            model_family="dummy_family",
            current_adapter_variant="dummy_variant",
        )
