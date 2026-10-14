"""Small first-read facade for provider-neutral execution.

The stable mental model is ``ForecastJob -> ExecutionProvider ->
ExecutionCoordinator -> V0.10 durable truth``. Specific failure subclasses,
provider metadata, and artifact constants remain as compatibility attributes and
in their owning submodules, but are not part of ``__all__``.
"""

from tsfm_lab.execution.contracts import (
    CancellationToken,
    ExecutionBackendError as ExecutionBackendError,
    ExecutionCancelledError as ExecutionCancelledError,
    ExecutionContext,
    ExecutionError,
    ExecutionPersistenceError as ExecutionPersistenceError,
    ExecutionProtocolError as ExecutionProtocolError,
    ExecutionResult,
    ExecutionTimeoutError as ExecutionTimeoutError,
    ProviderDescriptor as ProviderDescriptor,
    ProviderKind as ProviderKind,
    UnsupportedExecutionPolicyError as UnsupportedExecutionPolicyError,
)
from tsfm_lab.execution.coordinator import (
    FORECAST_ARTIFACT_NAME as FORECAST_ARTIFACT_NAME,
    ExecutionCoordinator,
)
from tsfm_lab.execution.providers import (
    ExecutionProvider,
    InProcessProvider,
    PythonSubprocessProvider,
)

__all__ = [
    "CancellationToken",
    "ExecutionContext",
    "ExecutionCoordinator",
    "ExecutionError",
    "ExecutionProvider",
    "ExecutionResult",
    "InProcessProvider",
    "PythonSubprocessProvider",
]
