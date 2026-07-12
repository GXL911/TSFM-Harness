import numpy as np
import pytest

from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)


DUMMY_SEMANTICS = ForecastSemantics(
    input_layout=InputLayout.FEATURE_AS_ITEM,
    cross_feature_semantics=CrossFeatureSemantics.SHARED_MODEL_INDEPENDENT,
    uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
    uses_future_covariates=False,
)


def make_result(
    *,
    point=None,
    quantiles=None,
    quantile_levels=None,
    point_kind=PointKind.BACKEND_MEAN,
) -> ForecastResult:
    return ForecastResult(
        point=np.zeros((24, 3), dtype=np.float32) if point is None else point,
        quantiles=(
            np.zeros((3, 24, 3), dtype=np.float32) if quantiles is None else quantiles
        ),
        quantile_levels=[0.1, 0.5, 0.9] if quantile_levels is None else quantile_levels,
        model_name="dummy",
        feature_names=["a", "b", "c"],
        point_kind=point_kind,
        semantics=DUMMY_SEMANTICS,
        metadata={},
    )


def test_forecast_result_validate_passes():
    make_result().validate()


def test_forecast_result_rejects_non_array_point():
    result = make_result(
        point=[[0.0, 0.0]],
        quantiles=np.zeros((1, 1, 2), dtype=np.float32),
        quantile_levels=[0.5],
    )
    result.feature_names = ["a", "b"]

    with pytest.raises(TypeError, match="point must be a numpy array"):
        result.validate()


def test_forecast_result_rejects_wrong_point_rank():
    result = make_result(point=np.zeros((2, 3, 1), dtype=np.float32))

    with pytest.raises(ValueError, match="point must have shape"):
        result.validate()


def test_forecast_result_rejects_inconsistent_shapes():
    result = make_result(point=np.zeros((24, 2), dtype=np.float32))

    with pytest.raises(ValueError, match="point shape is inconsistent"):
        result.validate()


def test_forecast_result_rejects_non_finite_point():
    result = make_result(
        point=np.array([[np.nan, 0.0]], dtype=np.float32),
        quantiles=np.zeros((1, 1, 2), dtype=np.float32),
        quantile_levels=[0.5],
    )
    result.feature_names = ["a", "b"]

    with pytest.raises(ValueError, match="point contains NaN or Inf"):
        result.validate()


def test_forecast_result_rejects_non_finite_quantiles():
    result = make_result(
        point=np.zeros((1, 2), dtype=np.float32),
        quantiles=np.array([[[0.0, np.inf]]], dtype=np.float32),
        quantile_levels=[0.5],
    )
    result.feature_names = ["a", "b"]

    with pytest.raises(ValueError, match="quantiles contains NaN or Inf"):
        result.validate()


def test_forecast_result_rejects_quantile_level_count_mismatch():
    result = make_result(quantile_levels=[0.1, 0.5])

    with pytest.raises(ValueError, match="len\\(quantile_levels\\)"):
        result.validate()


def test_forecast_result_rejects_feature_name_count_mismatch():
    result = make_result()
    result.feature_names = ["a", "b"]

    with pytest.raises(ValueError, match="len\\(feature_names\\)"):
        result.validate()


def test_forecast_result_rejects_unsorted_quantiles():
    result = make_result(quantile_levels=[0.5, 0.1, 0.9])

    with pytest.raises(ValueError, match="quantile_levels must be sorted"):
        result.validate()


def test_forecast_result_accepts_string_point_kind_value():
    result = make_result(point_kind="backend_mean")

    result.validate()

    assert result.point_kind is PointKind.BACKEND_MEAN


def test_q05_median_point_must_match_requested_median_slice():
    point = np.ones((2, 1), dtype=np.float32)
    quantiles = np.zeros((3, 2, 1), dtype=np.float32)
    quantiles[1] = point

    result = ForecastResult(
        point=point,
        quantiles=quantiles,
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="dummy",
        feature_names=["target"],
        point_kind=PointKind.Q0_5_MEDIAN,
        semantics=DUMMY_SEMANTICS,
        metadata={},
    )

    result.validate()


def test_q05_median_point_rejects_mismatched_requested_median_slice():
    result = ForecastResult(
        point=np.ones((2, 1), dtype=np.float32),
        quantiles=np.zeros((3, 2, 1), dtype=np.float32),
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="dummy",
        feature_names=["target"],
        point_kind=PointKind.Q0_5_MEDIAN,
        semantics=DUMMY_SEMANTICS,
        metadata={},
    )

    with pytest.raises(ValueError, match="q=0.5 quantile slice"):
        result.validate()

