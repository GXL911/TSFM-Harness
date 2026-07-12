import numpy as np
import pandas as pd
import pytest

from tsfm_lab.core.validation import (
    coerce_X_and_feature_names,
    validate_X,
    validate_pred_len,
    validate_quantiles,
)


def test_validate_x_rejects_1d():
    with pytest.raises(ValueError):
        validate_X(np.zeros(10))


def test_validate_x_accepts_one_context_row():
    X = validate_X(np.zeros((1, 2), dtype=np.float32))
    assert X.shape == (1, 2)


def test_validate_quantiles_sorts():
    qs = validate_quantiles([0.9, 0.1, 0.5])
    assert qs == [0.1, 0.5, 0.9]


def test_validate_quantiles_rejects_duplicates():
    with pytest.raises(ValueError, match="quantiles must be unique"):
        validate_quantiles([0.1, 0.1, 0.9])


def test_validate_pred_len_allows_horizon_longer_than_context_by_contract():
    assert validate_pred_len(pred_len=100) == 100


def test_validate_pred_len_rejects_bool():
    with pytest.raises(ValueError, match="not bool"):
        validate_pred_len(pred_len=True)


def test_validate_pred_len_rejects_non_integer_float():
    with pytest.raises(ValueError, match="must be an integer"):
        validate_pred_len(pred_len=2.5)


def test_dataframe_columns_are_preserved_as_feature_names():
    X = pd.DataFrame(
        {
            "price": [1.0, 2.0, 3.0],
            "load": [10.0, 11.0, 12.0],
        }
    )

    X_arr, feature_names = coerce_X_and_feature_names(X)

    assert X_arr.shape == (3, 2)
    assert X_arr.dtype.name == "float32"
    assert X_arr.flags.c_contiguous
    assert feature_names == ["price", "load"]


def test_feature_names_must_match_feature_count():
    with pytest.raises(ValueError, match="len\\(feature_names\\)"):
        coerce_X_and_feature_names(np.zeros((4, 2)), feature_names=["only_one"])


def test_feature_names_must_be_non_empty_and_unique():
    with pytest.raises(ValueError, match="non-empty"):
        coerce_X_and_feature_names(np.zeros((4, 2)), feature_names=["a", " "])

    with pytest.raises(ValueError, match="unique"):
        coerce_X_and_feature_names(np.zeros((4, 2)), feature_names=["a", "a"])
