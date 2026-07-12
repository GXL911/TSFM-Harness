import numpy as np
import pytest

from tsfm_lab.evaluation.split import split_single_holdout


def test_split_single_holdout_owns_total_length_constraint():
    full = np.arange(30, dtype=np.float32).reshape(10, 3)
    context, target = split_single_holdout(full, pred_len=4)

    assert context.shape == (6, 3)
    assert target.shape == (4, 3)
    np.testing.assert_array_equal(context, full[:-4])
    np.testing.assert_array_equal(target, full[-4:])


def test_split_single_holdout_rejects_horizon_without_context():
    with pytest.raises(ValueError, match="total_length > pred_len"):
        split_single_holdout(np.zeros((4, 2), dtype=np.float32), pred_len=4)
