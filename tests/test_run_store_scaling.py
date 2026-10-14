from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import RunStatus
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


def test_incremental_projection_reduces_schedule_replay_work_to_linear(tmp_path: Path) -> None:
    """Gate 0E: scheduling no longer replays the full event stream per append.

    One initial cache miss reads the empty stream. The only event-object replay in
    this measurement is the explicit final verification read, so replay work grows
    with the durable event count rather than with its square.
    """

    small_calls, small_replayed, small_events = _measure_schedule_replay_work(tmp_path, 4)
    large_calls, large_replayed, large_events = _measure_schedule_replay_work(tmp_path, 8)

    assert (small_calls, small_replayed, small_events) == (2, 5, 5)
    assert (large_calls, large_replayed, large_events) == (2, 9, 9)
    assert large_replayed - small_replayed == large_events - small_events == 4


def test_fresh_store_replay_matches_cached_projection(tmp_path: Path) -> None:
    root = tmp_path / "runs-recovery"
    run_id = "recovery"
    store = FileRunStore(root)
    store.start_run(run_id, payload={"purpose": "gate-0e"})
    jobs = [_job(run_id, index) for index in range(3)]
    for job in jobs:
        store.schedule_job(job)

    cached_state = store.load_state(run_id)
    fresh_state = FileRunStore(root).load_state(run_id)

    assert fresh_state == cached_state
    assert fresh_state.last_sequence == 4
    assert tuple(fresh_state.jobs) == tuple(job.job_id for job in jobs)

    reloaded_state = store.reload_state(run_id)
    assert reloaded_state == fresh_state


def test_failed_durable_append_does_not_advance_cached_projection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import tsfm_lab.runtime.store as store_module

    store = FileRunStore(tmp_path / "runs-failure")
    run_id = "failed-write"
    initial = store.load_state(run_id)
    assert initial.status is RunStatus.NEW
    assert initial.last_sequence == 0

    def fail_write(path: Path, data: bytes) -> None:
        raise OSError("synthetic durable write failure")

    monkeypatch.setattr(store_module, "_atomic_write", fail_write)
    with pytest.raises(OSError, match="synthetic durable write failure"):
        store.append_event(run_id, RunEventType.RUN_STARTED)

    cached_after_failure = store.load_state(run_id)
    assert cached_after_failure.status is RunStatus.NEW
    assert cached_after_failure.last_sequence == 0
    assert store.read_events(run_id) == ()
