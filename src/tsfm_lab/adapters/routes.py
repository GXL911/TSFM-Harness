"""Declarative public routes; importing this catalog never imports a backend.

Capabilities describe the current adapter implementation, not upstream claims.
Constraint profiles are reference files, not proof of the installed environment.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class RouteDefinition:
    module: str
    class_name: str
    capability_profile: str
    packages: tuple[str, ...] = ()
    constraint_profiles: tuple[str, ...] = ()
    evidence_verifier: str | None = None


ROUTE_DEFINITIONS = {
    "last_value": RouteDefinition("tsfm_lab.adapters.baselines", "LastValueForecaster", "baseline"),
    "seasonal_naive": RouteDefinition(
        "tsfm_lab.adapters.baselines", "SeasonalNaiveForecaster", "baseline"
    ),
    "moving_average": RouteDefinition(
        "tsfm_lab.adapters.baselines", "MovingAverageForecaster", "baseline"
    ),
    "chronos2": RouteDefinition(
        "tsfm_lab.adapters.chronos2_autogluon",
        "Chronos2AutoGluonForecaster",
        "chronos2_autogluon",
        ("autogluon.timeseries", "torch", "transformers", "chronos-forecasting", "huggingface-hub"),
        ("constraints/chronos2.txt",),
    ),
    "chronos2_direct": RouteDefinition(
        "tsfm_lab.adapters.chronos2_direct",
        "Chronos2DirectForecaster",
        "chronos2_direct",
        ("chronos-forecasting", "torch", "transformers", "accelerate", "huggingface-hub"),
        ("constraints/chronos2_direct.txt", "constraints/chronos2_native_cpu.txt"),
        evidence_verifier="tsfm_lab.adapters.chronos2_direct",
    ),
    "timesfm": RouteDefinition(
        "tsfm_lab.adapters.timesfm_transformers",
        "TimesFMTransformersForecaster",
        "timesfm",
        ("torch", "transformers", "accelerate", "huggingface-hub"),
        ("constraints/timesfm25.txt",),
    ),
    "timesfm3_native": RouteDefinition(
        "tsfm_lab.adapters.timesfm3_native",
        "TimesFM3NativeForecaster",
        "timesfm3_native",
        ("timesfm", "torch", "huggingface-hub", "safetensors"),
        ("constraints/timesfm3_native_cpu.txt",),
        evidence_verifier="tsfm_lab.adapters.timesfm3_native",
    ),
    "moirai2": RouteDefinition(
        "tsfm_lab.adapters.moirai2_uni2ts",
        "Moirai2Uni2TSForecaster",
        "moirai2",
        ("uni2ts", "gluonts", "torch", "huggingface-hub"),
        ("constraints/moirai2.txt",),
    ),
    "toto2": RouteDefinition(
        "tsfm_lab.adapters.toto2",
        "Toto2Forecaster",
        "toto2",
        ("toto-2", "torch", "huggingface-hub"),
        ("constraints/toto2.txt",),
    ),
}
