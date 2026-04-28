import pytest

from tsfm_lab.core.input_modes import FEATURE_AS_ITEM_UNIVARIATE
from tsfm_lab.core.metadata import CORE_METADATA_KEYS, make_adapter_metadata


def test_make_adapter_metadata_contains_core_keys():
    metadata = make_adapter_metadata(
        backend="dummy",
        model_id="dummy-model",
        adapter_input_mode=FEATURE_AS_ITEM_UNIVARIATE,
        input_contract="X[T,F] -> dummy",
        uses_future_covariates=False,
        native_multivariate_mode=False,
        model_family="dummy-family",
        current_adapter_variant="dummy-variant",
        extra_field=123,
    )

    assert CORE_METADATA_KEYS <= set(metadata)
    assert metadata["model_id"] == "dummy-model"
    assert metadata["extra_field"] == 123


def test_make_adapter_metadata_rejects_invalid_input_mode():
    with pytest.raises(ValueError, match="Invalid adapter_input_mode"):
        make_adapter_metadata(
            backend="dummy",
            adapter_input_mode="native_multiariate",
            input_contract="X[T,F] -> dummy",
            uses_future_covariates=False,
            native_multivariate_mode=False,
            model_family="dummy-family",
            current_adapter_variant="dummy-variant",
        )
