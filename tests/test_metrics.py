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
from tsfm_lab.evaluation.metrics import (
    evaluate_forecast,
    interval_coverage,
    interval_width,
    mae,
    mean_pinball_loss,
    pinball_loss,
    quantile_crossing_rate,
    rmse,
)


DUMMY_SEMANTICS = ForecastSemantics(
    input_layout=InputLayout.FEATURE_AS_ITEM,
    cross_feature_semantics=CrossFeatureSemantics.SHARED_MODEL_INDEPENDENT,
    uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
    uses_future_covariates=False,
)


def make_result() -> ForecastResult:
    return ForecastResult(
        point=np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32),
        quantiles=np.array(
            [
                [[0.0, 1.0], [2.0, 3.0]],
                [[1.0, 2.0], [3.0, 4.0]],
                [[2.0, 3.0], [4.0, 5.0]],
            ],
            dtype=np.float32,
        ),
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="dummy",
        feature_names=["a", "b"],
        point_kind=PointKind.BACKEND_MEAN,
        semantics=DUMMY_SEMANTICS,
        metadata={},
    )


def test_point_metrics():
    y_true = np.array([[1.0, 1.0], [5.0, 4.0]], dtype=np.float32)
    y_pred = np.array([[2.0, 1.0], [3.0, 4.0]], dtype=np.float32)

    assert mae(y_true, y_pred) == pytest.approx(0.75)
    assert rmse(y_true, y_pred) == pytest.approx(np.sqrt(1.25))


def test_pinball_loss_for_one_quantile():
    y_true = np.array([[2.0, 0.0]], dtype=np.float32)
    q_pred = np.array([[1.0, 1.0]], dtype=np.float32)

    assert pinball_loss(y_true, q_pred, q=0.9) == pytest.approx(0.5)


def test_mean_pinball_loss_uses_all_result_quantiles():
    y_true = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)
    result = make_result()

    assert mean_pinball_loss(y_true, result) == pytest.approx(0.06666667)


def test_interval_metrics():
    y_true = np.array([[1.5, 2.5], [3.5, 10.0]], dtype=np.float32)
    result = make_result()

    assert interval_coverage(y_true, result, lower=0.1, upper=0.9) == pytest.approx(0.75)
    assert interval_width(result, lower=0.1, upper=0.9) == pytest.approx(2.0)


def test_interval_metrics_reject_missing_quantiles():
    y_true = np.ones((2, 2), dtype=np.float32)
    result = make_result()

    with pytest.raises(ValueError, match="lower=0.2 not found"):
        interval_coverage(y_true, result, lower=0.2, upper=0.9)

    with pytest.raises(ValueError, match="upper=0.8 not found"):
        interval_width(result, lower=0.1, upper=0.8)


def test_evaluate_forecast_returns_expected_scores():
    y_true = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)
    result = make_result()

    scores = evaluate_forecast(y_true, result)

    assert set(scores) == {
        "mae",
        "rmse",
        "mean_pinball_loss",
        "coverage_80",
        "width_80",
    }
    assert scores["mae"] == pytest.approx(0.0)
    assert scores["rmse"] == pytest.approx(0.0)
    assert scores["coverage_80"] == pytest.approx(1.0)
    assert scores["width_80"] == pytest.approx(2.0)


def test_evaluate_forecast_error_uses_point_contract_language():
    result = make_result()
    y_true = np.zeros((3, 2), dtype=np.float32)

    with pytest.raises(ValueError, match="result.point shape"):
        evaluate_forecast(y_true, result)


def test_evaluate_forecast_rejects_y_true_shape_mismatch():
    result = make_result()
    y_true = np.zeros((3, 2), dtype=np.float32)

    with pytest.raises(ValueError, match="y_true shape"):
        evaluate_forecast(y_true, result)


def test_quantile_crossing_rate_reports_crossings_without_reordering():
    result = ForecastResult(
        point=np.zeros((2, 1), dtype=np.float32),
        quantiles=np.array(
            [
                [[1.0], [3.0]],
                [[0.0], [4.0]],
                [[2.0], [2.0]],
            ],
            dtype=np.float32,
        ),
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="dummy",
        feature_names=["a"],
        point_kind=PointKind.BACKEND_MEAN,
        semantics=DUMMY_SEMANTICS,
        metadata={},
    )

    assert quantile_crossing_rate(result) == pytest.approx(0.5)
