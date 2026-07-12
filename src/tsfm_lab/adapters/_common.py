"""Shared adapter helpers.

These helpers keep concrete adapters focused on backend-specific dataflow:
input coercion, common scalar validation, result construction, and validation
are centralized here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from tsfm_lab.core.metadata import make_adapter_metadata
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.validation import (
    coerce_X_and_feature_names,
    validate_pred_len,
    validate_quantiles,
)


@dataclass(frozen=True)
class PreparedForecastInput:
    """Normalized inputs shared by every adapter implementation.

    Adapter code should use this object instead of re-validating raw user
    inputs. It guarantees a finite contiguous ``float32`` ``X[L, F]`` context matrix, feature names
    aligned to ``F``, sorted unique quantiles, and a valid forecast horizon.
    """

    X: np.ndarray
    feature_names: list[str]
    quantiles: list[float]
    pred_len: int


def prepare_forecast_input(
    X,
    *,
    quantiles,
    pred_len: int,
    feature_names: list[str] | None = None,
) -> PreparedForecastInput:
    """Validate and normalize the common public adapter input.

    This function is the boundary between user-facing inputs and backend-specific
    conversions. Concrete adapters should call it first, then only handle their
    own native tensor/dataframe layout.
    """

    X_arr, resolved_feature_names = coerce_X_and_feature_names(
        X,
        feature_names=feature_names,
    )
    resolved_quantiles = validate_quantiles(quantiles)
    resolved_pred_len = validate_pred_len(pred_len)

    return PreparedForecastInput(
        X=X_arr,
        feature_names=resolved_feature_names,
        quantiles=resolved_quantiles,
        pred_len=resolved_pred_len,
    )


def build_forecast_result(
    *,
    mean,
    quantiles,
    quantile_levels: list[float],
    model_name: str,
    feature_names: list[str],
    metadata: dict[str, Any],
) -> ForecastResult:
    """Build and validate the standard adapter result object.

    The argument name ``mean`` is retained because ``ForecastResult`` still uses
    it as the backward-compatible storage field. Semantically this should be the
    canonical point forecast and should be read through ``result.point``.
    """

    result = ForecastResult(
        mean=np.asarray(mean, dtype=np.float32),
        quantiles=np.asarray(quantiles, dtype=np.float32),
        quantile_levels=list(quantile_levels),
        model_name=model_name,
        feature_names=list(feature_names),
        metadata=metadata,
    )
    result.validate()
    return result


def build_adapter_result(
    *,
    mean,
    quantiles,
    quantile_levels: list[float],
    model_name: str,
    feature_names: list[str],
    backend: str,
    adapter_input_mode: str,
    input_contract: str,
    uses_future_covariates: bool,
    native_multivariate_mode: bool,
    model_family: str,
    current_adapter_variant: str,
    model_id: str | None = None,
    point_forecast_source: str = "backend_mean",
    **metadata_extra: Any,
) -> ForecastResult:
    """Build a ``ForecastResult`` with standardized adapter metadata.

    ``ForecastResult.mean`` remains the backward-compatible storage field, but
    adapter authors must record where that point forecast came from. For
    probabilistic-only backends this is often ``q0.5_median`` rather than a
    statistical expectation.
    """

    metadata_extra.setdefault("point_forecast_source", point_forecast_source)

    metadata = make_adapter_metadata(
        backend=backend,
        model_id=model_id,
        adapter_input_mode=adapter_input_mode,
        input_contract=input_contract,
        uses_future_covariates=uses_future_covariates,
        native_multivariate_mode=native_multivariate_mode,
        model_family=model_family,
        current_adapter_variant=current_adapter_variant,
        **metadata_extra,
    )

    return build_forecast_result(
        mean=mean,
        quantiles=quantiles,
        quantile_levels=quantile_levels,
        model_name=model_name,
        feature_names=feature_names,
        metadata=metadata,
    )
