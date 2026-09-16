from __future__ import annotations

from collections.abc import Iterator

from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.protocol.request import ForecastRequest, build_forecast_request
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.protocol.window import ForecastWindow, materialize_window
from tsfm_lab.tasks.spec import ForecastTaskSpec


def iter_windows(
    dataset: ForecastDataset,
    task: ForecastTaskSpec,
    protocol: RollingOriginProtocol,
) -> Iterator[ForecastWindow]:
    """Yield canonical evaluation windows for every series and origin.

    This is the evaluation/control-plane path. Callers that execute models
    should prefer :func:`iter_requests`, which does not expose ground truth.
    """

    if dataset.spec != task.dataset:
        raise ValueError("dataset.spec must exactly match task.dataset.")

    for series_key in dataset.series_keys():
        total_length = dataset.series_length(series_key)
        origins = protocol.enumerate_origins(task, total_length=total_length)
        for origin in origins:
            yield materialize_window(dataset, task, origin, series_key=series_key)


def iter_requests(
    dataset: ForecastDataset,
    task: ForecastTaskSpec,
    protocol: RollingOriginProtocol,
) -> Iterator[ForecastRequest]:
    """Yield only ground-truth-free requests for the execution plane."""

    for window in iter_windows(dataset, task, protocol):
        yield build_forecast_request(window, task)
