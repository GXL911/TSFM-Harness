from __future__ import annotations

from pathlib import Path

import pandas as pd

from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.origin import ForecastOrigin


class _ReplayCountingRunStore(FileRunStore):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.read_events_calls = 0
        self.replayed_event_objects = 0

    def read_events(self, run_id: str):
        events = super().read_events(run_id)
        self.read_events_calls += 1
        self.replayed_event_objects += len(events)
        return events


def _job(run_id: str, index: int) -> ForecastJob:
    request = ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(
            target_start_index=4 + index,
            timestamp=f"2026-01-{index + 1:02d}T04:00:00+00:00",
        ),
        series_key=(),
        horizon=1,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame({"y": [1.0, 2.0, 3.0, float(index + 4)]}),
        history_available=pd.DataFrame({"y": [True, True, True, True]}, dtype=bool),
        future_known=pd.DataFrame(index=range(1)),
        static_features={},
    )
    return ForecastJob(
        run_id=run_id,
        request=request,
        model_route=ModelRoute.from_dict("last_value"),
        runtime_policy=RuntimePolicy(),
    )


def _measure_schedule_replay_work(tmp_path: Path, jobs: int) -> tuple[int, int, int]:
    store = _ReplayCountingRunStore(tmp_path / f"runs-{jobs}")
    run_id = f"replay-{jobs}"
    store.start_run(run_id)
    for index in range(jobs):
        store.schedule_job(_job(run_id, index))
    final_event_count = len(store.read_events(run_id))
    return store.read_events_calls, store.replayed_event_objects, final_event_count


def test_pre_optimization_schedule_path_exhibits_quadratic_replay_work(tmp_path: Path) -> None:
    """Freeze the Gate 0E baseline before adding an incremental state cache.

    For N scheduled jobs the current implementation performs two full state
    replays per job (``load_state`` then ``append_event``), plus one final read.
    The deterministic count of durable event objects re-read is therefore
    ``(N + 1)^2``. This test is intentionally replaced by a linear-work gate in
    the optimization commit; Git history preserves this measured baseline.
    """

    small_calls, small_replayed, small_events = _measure_schedule_replay_work(tmp_path, 4)
    large_calls, large_replayed, large_events = _measure_schedule_replay_work(tmp_path, 8)

    assert (small_calls, small_replayed, small_events) == (10, 25, 5)
    assert (large_calls, large_replayed, large_events) == (18, 81, 9)
    assert large_replayed > 3 * small_replayed
