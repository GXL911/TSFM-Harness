"""Small first-read facade for provider-neutral execution.

The stable mental model is ``ForecastJob -> ExecutionProvider ->
ExecutionCoordinator -> V0.10 durable truth``. Specific failure subclasses,
provider metadata, and artifact constants remain available from their owning
submodules for advanced use and compatibility, but are not part of ``__all__``.
"""

from tsfm_lab.execution.contracts import (
    CancellationToken,
    ExecutionBackendError,
    ExecutionCancelledError,
    ExecutionContext,
    ExecutionError,
    ExecutionPersistenceError,
    ExecutionProtocolError,
    ExecutionResult,
    ExecutionTimeoutError,
    ProviderDescriptor,
    ProviderKind,
    UnsupportedExecutionPolicyError,
)
from tsfm_lab.execution.coordinator import FORECAST_ARTIFACT_NAME, ExecutionCoordinator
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
