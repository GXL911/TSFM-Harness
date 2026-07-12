from tsfm_lab.core.contracts import (
    CORE_METADATA_KEYS,
    REQUIRED_METRICS,
    REQUIRED_REFERENCE_RESULT_FIELDS,
)
from tsfm_lab.core.metadata import CORE_METADATA_KEYS as METADATA_CORE_KEYS
from tsfm_lab.core.semantics import InputLayout


def test_contract_constants_are_shared_with_metadata():
    assert METADATA_CORE_KEYS is CORE_METADATA_KEYS
    assert "model_id" in CORE_METADATA_KEYS
    assert InputLayout.FEATURE_AS_ITEM.value == "feature_as_item"
    assert "forecast_semantics" in REQUIRED_REFERENCE_RESULT_FIELDS
    assert {"mae", "rmse", "mean_pinball_loss"} <= REQUIRED_METRICS
