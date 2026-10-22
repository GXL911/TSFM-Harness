from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import pandas as pd

from tsfm_lab.adapters.routes import ROUTE_DEFINITIONS
from tsfm_lab.protocol.request import ForecastRequest


class CapabilitySupport(str, Enum):
    """Evidence-aware support status for one current adapter route."""

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNVERIFIED = "unverified"


class FrequencyRequirement(str, Enum):
    """How the current adapter route obtains regular-frequency semantics."""

    NOT_USED = "not_used"
    ADAPTER_CONFIG_REQUIRED = "adapter_config_required"
    REQUEST_REQUIRED = "request_required"


class AdapterCapabilityError(ValueError):
    """Raised when a ForecastRequest is not legal for one adapter route."""


@dataclass(frozen=True)
class AdapterCapabilities:
    """Machine-checkable capabilities of one *current adapter route*.

    These fields describe what the repository implementation can consume, not
    what the broader upstream model family may support. ``UNVERIFIED`` means the
    current source path is plausible but the route does not yet have enough
    repository evidence to admit the request by default.
    """

    request_native: bool
    multiple_targets: CapabilitySupport
    past_covariates: CapabilitySupport
    future_covariates: CapabilitySupport
    static_features: CapabilitySupport
    history_availability_mask: CapabilitySupport
    joint_multi_series: CapabilitySupport
    point_only: CapabilitySupport
    quantile_forecast: CapabilitySupport
    supported_quantile_levels: tuple[float, ...] | None = None
    frequency_requirement: FrequencyRequirement = FrequencyRequirement.NOT_USED

    def __post_init__(self) -> None:
        if not isinstance(self.request_native, bool):
            raise TypeError("request_native must be bool.")
        for field_name in (
            "multiple_targets",
            "past_covariates",
            "future_covariates",
            "static_features",
            "history_availability_mask",
            "joint_multi_series",
            "point_only",
            "quantile_forecast",
        ):
            object.__setattr__(
                self,
                field_name,
                CapabilitySupport(getattr(self, field_name)),
            )
        object.__setattr__(
            self,
            "frequency_requirement",
            FrequencyRequirement(self.frequency_requirement),
        )
        if self.supported_quantile_levels is not None:
            levels = tuple(float(q) for q in self.supported_quantile_levels)
            if tuple(sorted(set(levels))) != levels:
                raise ValueError("supported_quantile_levels must be sorted and unique.")
            if any(not 0.0 < q < 1.0 for q in levels):
                raise ValueError("supported_quantile_levels must lie strictly inside (0, 1).")
            if self.quantile_forecast is CapabilitySupport.UNSUPPORTED:
                raise ValueError(
                    "supported_quantile_levels cannot be set when quantile_forecast is unsupported."
                )
            object.__setattr__(self, "supported_quantile_levels", levels)

    @classmethod
    def legacy_target_only(cls) -> AdapterCapabilities:
        """Conservative default for unregistered legacy X[L,F] subclasses."""

        return cls(
            request_native=False,
            multiple_targets=CapabilitySupport.SUPPORTED,
            past_covariates=CapabilitySupport.UNSUPPORTED,
            future_covariates=CapabilitySupport.UNSUPPORTED,
            static_features=CapabilitySupport.UNSUPPORTED,
            history_availability_mask=CapabilitySupport.UNSUPPORTED,
            joint_multi_series=CapabilitySupport.UNSUPPORTED,
            point_only=CapabilitySupport.SUPPORTED,
            quantile_forecast=CapabilitySupport.SUPPORTED,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "request_native": self.request_native,
            "multiple_targets": self.multiple_targets.value,
            "past_covariates": self.past_covariates.value,
            "future_covariates": self.future_covariates.value,
            "static_features": self.static_features.value,
            "history_availability_mask": self.history_availability_mask.value,
            "joint_multi_series": self.joint_multi_series.value,
            "point_only": self.point_only.value,
            "quantile_forecast": self.quantile_forecast.value,
            "supported_quantile_levels": (
                None
                if self.supported_quantile_levels is None
                else list(self.supported_quantile_levels)
            ),
            "frequency_requirement": self.frequency_requirement.value,
        }

    def incompatibilities(self, request: ForecastRequest) -> tuple[str, ...]:
        """Return semantic incompatibilities without loading a backend."""

        if not isinstance(request, ForecastRequest):
            raise TypeError("request must be a ForecastRequest.")

        errors: list[str] = []
        if len(request.target_columns) > 1:
            _append_support_error(errors, self.multiple_targets, "multiple target columns")
        if request.past_covariates:
            _append_support_error(errors, self.past_covariates, "past covariates")
        if request.future_covariates:
            _append_support_error(errors, self.future_covariates, "future covariates")
        if request.static_feature_names:
            _append_support_error(errors, self.static_features, "static features")
        if not request.history_available.to_numpy(dtype=bool).all():
            _append_support_error(
                errors,
                self.history_availability_mask,
                "history availability masks / unavailable history cells",
            )

        if request.quantiles:
            _append_support_error(errors, self.quantile_forecast, "quantile forecasts")
            if (
                self.quantile_forecast is CapabilitySupport.SUPPORTED
                and self.supported_quantile_levels is not None
            ):
                allowed = set(self.supported_quantile_levels)
                unsupported = tuple(q for q in request.quantiles if q not in allowed)
                if unsupported:
                    errors.append(
                        "requested quantiles are outside the route's supported levels: "
                        f"unsupported={list(unsupported)}, "
                        f"supported={list(self.supported_quantile_levels)}."
                    )
        else:
            _append_support_error(errors, self.point_only, "point-only requests")

        if (
            self.frequency_requirement is FrequencyRequirement.REQUEST_REQUIRED
            and request.frequency is None
        ):
            errors.append("a regular request.frequency is required by this adapter route.")
        return tuple(errors)


def _append_support_error(
    errors: list[str],
    status: CapabilitySupport,
    label: str,
) -> None:
    if status is CapabilitySupport.SUPPORTED:
        return
    if status is CapabilitySupport.UNSUPPORTED:
        errors.append(f"{label} are unsupported by this adapter route.")
    else:
        errors.append(f"{label} are not verified for this adapter route.")


def frequencies_equivalent(left: str, right: str) -> bool:
    """Compare pandas-compatible regular frequencies without alias spelling noise."""

    try:
        return pd.tseries.frequencies.to_offset(left) == pd.tseries.frequencies.to_offset(right)
    except (TypeError, ValueError):
        return str(left) == str(right)


def configured_frequency_incompatibilities(
    *,
    request: ForecastRequest,
    configured_frequency: str | None,
    model_name: str,
) -> tuple[str, ...]:
    """Validate routes whose backend frequency comes from adapter configuration."""

    if configured_frequency is None or not str(configured_frequency).strip():
        return (
            f"{model_name} requires adapter configuration `freq`; the current route "
            "does not automatically wire ForecastRequest.frequency into the backend.",
        )
    if request.frequency is not None and not frequencies_equivalent(
        request.frequency,
        str(configured_frequency),
    ):
        return (
            f"{model_name} configured freq={configured_frequency!r} is incompatible with "
            f"request.frequency={request.frequency!r}.",
        )
    return ()


def require_adapter_compatible(
    capabilities: AdapterCapabilities,
    request: ForecastRequest,
    *,
    extra_errors: tuple[str, ...] = (),
) -> None:
    """Fail closed before backend execution when route capability is insufficient."""

    errors = capabilities.incompatibilities(request) + tuple(extra_errors)
    if errors:
        detail = "\n- ".join(errors)
        raise AdapterCapabilityError(
            f"ForecastRequest is incompatible with adapter route:\n- {detail}"
        )


_SUPPORTED = CapabilitySupport.SUPPORTED
_UNSUPPORTED = CapabilitySupport.UNSUPPORTED
_UNVERIFIED = CapabilitySupport.UNVERIFIED
_FIXED_DECILES = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def _legacy_profile(
    *,
    point_only: CapabilitySupport,
    quantile_levels: tuple[float, ...] | None = None,
    frequency_requirement: FrequencyRequirement = FrequencyRequirement.NOT_USED,
) -> AdapterCapabilities:
    return AdapterCapabilities(
        request_native=False,
        multiple_targets=_SUPPORTED,
        past_covariates=_UNSUPPORTED,
        future_covariates=_UNSUPPORTED,
        static_features=_UNSUPPORTED,
        history_availability_mask=_UNSUPPORTED,
        joint_multi_series=_UNSUPPORTED,
        point_only=point_only,
        quantile_forecast=_SUPPORTED,
        supported_quantile_levels=quantile_levels,
        frequency_requirement=frequency_requirement,
    )


BASELINE_CAPABILITIES = _legacy_profile(point_only=_SUPPORTED)
CHRONOS2_AUTOGLUON_CAPABILITIES = _legacy_profile(
    point_only=_UNVERIFIED,
    frequency_requirement=FrequencyRequirement.ADAPTER_CONFIG_REQUIRED,
)
CHRONOS2_DIRECT_CAPABILITIES = AdapterCapabilities(
    request_native=True,
    multiple_targets=_SUPPORTED,
    past_covariates=_SUPPORTED,
    future_covariates=_SUPPORTED,
    static_features=_UNSUPPORTED,
    history_availability_mask=_SUPPORTED,
    joint_multi_series=_UNSUPPORTED,
    point_only=_SUPPORTED,
    quantile_forecast=_SUPPORTED,
)
TIMESFM_CAPABILITIES = _legacy_profile(
    point_only=_SUPPORTED,
    quantile_levels=_FIXED_DECILES,
)
TIMESFM3_NATIVE_CAPABILITIES = AdapterCapabilities(
    request_native=True,
    multiple_targets=_SUPPORTED,
    past_covariates=_SUPPORTED,
    future_covariates=_SUPPORTED,
    static_features=_UNSUPPORTED,
    history_availability_mask=_SUPPORTED,
    joint_multi_series=_UNSUPPORTED,
    point_only=_SUPPORTED,
    quantile_forecast=_SUPPORTED,
    supported_quantile_levels=_FIXED_DECILES,
)
MOIRAI2_CAPABILITIES = _legacy_profile(
    point_only=_SUPPORTED,
    frequency_requirement=FrequencyRequirement.ADAPTER_CONFIG_REQUIRED,
)
TOTO2_CAPABILITIES = _legacy_profile(
    point_only=_UNSUPPORTED,
    quantile_levels=_FIXED_DECILES,
)


_CAPABILITY_PROFILES = {
    "baseline": BASELINE_CAPABILITIES,
    "chronos2_autogluon": CHRONOS2_AUTOGLUON_CAPABILITIES,
    "chronos2_direct": CHRONOS2_DIRECT_CAPABILITIES,
    "timesfm": TIMESFM_CAPABILITIES,
    "timesfm3_native": TIMESFM3_NATIVE_CAPABILITIES,
    "moirai2": MOIRAI2_CAPABILITIES,
    "toto2": TOTO2_CAPABILITIES,
}

REGISTERED_ADAPTER_CAPABILITIES: dict[str, AdapterCapabilities] = {
    name: _CAPABILITY_PROFILES[route.capability_profile]
    for name, route in ROUTE_DEFINITIONS.items()
}


def capabilities_for_model_name(model_name: str) -> AdapterCapabilities:
    """Return the audited capability profile for one registered public route."""

    try:
        return REGISTERED_ADAPTER_CAPABILITIES[model_name]
    except KeyError as exc:
        raise KeyError(f"no audited AdapterCapabilities for model_name={model_name!r}.") from exc
