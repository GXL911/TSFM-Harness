from typing import Any

from tsfm_lab.core.contracts import CORE_METADATA_KEYS


__all__ = [
    "CORE_METADATA_KEYS",
    "make_adapter_metadata",
]


def make_adapter_metadata(
    *,
    backend: str,
    input_contract: str,
    model_family: str,
    current_adapter_variant: str,
    model_id: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Build standardized metadata recorded on every ``ForecastResult``.

    The shared keys are intentionally machine-checkable so reference validators,
    result artifacts, and docs can agree on adapter semantics.
    """

    metadata = {
        "backend": backend,
        "model_id": model_id,
        "input_contract": input_contract,
        "model_family": model_family,
        "current_adapter_variant": current_adapter_variant,
    }
    metadata.update(extra)
    return metadata
