from typing import Any


CORE_METADATA_KEYS = {
    "backend",
    "adapter_input_mode",
    "input_contract",
    "uses_future_covariates",
    "native_multivariate_mode",
    "model_family",
    "current_adapter_variant",
}


def make_adapter_metadata(
    *,
    backend: str,
    adapter_input_mode: str,
    input_contract: str,
    uses_future_covariates: bool,
    native_multivariate_mode: bool,
    model_family: str,
    current_adapter_variant: str,
    model_id: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    metadata = {
        "backend": backend,
        "model_id": model_id,
        "adapter_input_mode": adapter_input_mode,
        "input_contract": input_contract,
        "uses_future_covariates": uses_future_covariates,
        "native_multivariate_mode": native_multivariate_mode,
        "model_family": model_family,
        "current_adapter_variant": current_adapter_variant,
    }
    metadata.update(extra)
    return metadata
