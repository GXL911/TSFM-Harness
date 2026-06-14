from typing import Any

from tsfm_lab.core.contracts import CORE_METADATA_KEYS, VALID_ADAPTER_INPUT_MODES


__all__ = [
    "CORE_METADATA_KEYS",
    "make_adapter_metadata",
]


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
    point_forecast_source: str = "backend_mean",
    **extra: Any,
) -> dict[str, Any]:
    """Build standardized metadata recorded on every ``ForecastResult``.

    The shared keys are intentionally machine-checkable so reference validators,
    result artifacts, and docs can agree on adapter semantics.
    """

    if adapter_input_mode not in VALID_ADAPTER_INPUT_MODES:
        raise ValueError(
            f"Invalid adapter_input_mode={adapter_input_mode!r}. "
            f"Valid modes: {sorted(VALID_ADAPTER_INPUT_MODES)}."
        )

    metadata = {
        "backend": backend,
        "model_id": model_id,
        "adapter_input_mode": adapter_input_mode,
        "input_contract": input_contract,
        "uses_future_covariates": uses_future_covariates,
        "native_multivariate_mode": native_multivariate_mode,
        "model_family": model_family,
        "current_adapter_variant": current_adapter_variant,
        "point_forecast_source": point_forecast_source,
    }
    metadata.update(extra)
    return metadata
