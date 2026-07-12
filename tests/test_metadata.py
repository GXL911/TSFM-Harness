from tsfm_lab.core.metadata import CORE_METADATA_KEYS, make_adapter_metadata


def test_make_adapter_metadata_contains_core_keys():
    metadata = make_adapter_metadata(
        backend="dummy",
        model_id="dummy-model",
        input_contract="X[T,F] -> dummy",
        model_family="dummy-family",
        current_adapter_variant="dummy-variant",
        extra_field=123,
    )

    assert CORE_METADATA_KEYS <= set(metadata)
    assert metadata["model_id"] == "dummy-model"
    assert metadata["extra_field"] == 123
