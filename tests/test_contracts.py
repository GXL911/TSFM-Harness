from tsfm_lab.core.contracts import (
    CORE_METADATA_KEYS,
    FEATURE_AS_ITEM_UNIVARIATE,
    REQUIRED_CAPABILITY_FIELDS,
    REQUIRED_METRICS,
    REQUIRED_REFERENCE_RESULT_FIELDS,
    VALID_ADAPTER_INPUT_MODES,
)
from tsfm_lab.core.metadata import CORE_METADATA_KEYS as METADATA_CORE_KEYS


def test_contract_constants_are_shared_with_metadata():
    assert METADATA_CORE_KEYS is CORE_METADATA_KEYS
    assert "model_id" in CORE_METADATA_KEYS
    assert FEATURE_AS_ITEM_UNIVARIATE in VALID_ADAPTER_INPUT_MODES
    assert "adapter_input_mode" in REQUIRED_REFERENCE_RESULT_FIELDS
    assert {"mae", "rmse", "mean_pinball_loss"} <= REQUIRED_METRICS
    assert "current_adapter_uses_family_capability" in REQUIRED_CAPABILITY_FIELDS
