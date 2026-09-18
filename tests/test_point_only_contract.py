from __future__ import annotations

import numpy as np
import pandas as pd

from tsfm_lab.core.forecast_artifact import forecast_result_from_artifact_bytes
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.contracts import EvaluationTarget, build_evaluation_request
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.records import MetricStatus
from tsfm_lab.execution import ExecutionCoordinator, InProcessProvider
from tsfm_lab.protocol.request import build_forecast_request
from tsfm_lab.protocol.window import materialize_window
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _dataset_and_task(*, quantiles: tuple[float, ...]):
    spec = DatasetSpec(
        dataset_id="point-only-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="point-only-rev-1",
    )
    dataset = ForecastDataset(
        spec=spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=6, freq="h"),
                "y": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            }
        ),
    )
    task = ForecastTaskSpec(
        task_id="point-only-task",
        dataset=spec,
        horizon=2,
        context_length=4,
        quantiles=quantiles,
    )
    return dataset, task


def test_point_only_quantiles_are_part_of_task_identity() -> None:
    _, point_only = _dataset_and_task(quantiles=())
    _, probabilistic = _dataset_and_task(quantiles=(0.1, 0.5, 0.9))

    assert point_only.quantiles == ()
    assert point_only.fingerprint() != probabilistic.fingerprint()


def test_point_only_contract_flows_through_execution_artifact_and_evaluation(tmp_path) -> None:
    dataset, task = _dataset_and_task(quantiles=())
    window = materialize_window(
        dataset,
        task,
        ForecastOrigin(target_start_index=4, origin_id="delivery-origin"),
    )
    request = build_forecast_request(window, task)

    assert request.quantiles == ()

    job = ForecastJob(
        run_id="point-only-run",
        request=request,
        model_route=ModelRoute.from_dict("last_value"),
        runtime_policy=RuntimePolicy(),
    )
    store = FileRunStore(tmp_path / "runs")
    store.start_run(job.run_id)
    provider = InProcessProvider()
    coordinator = ExecutionCoordinator(store, provider)
    coordinator.schedule_job(job)
    result = coordinator.execute_job(job)

    assert result.forecast.point.shape == (2, 1)
    assert result.forecast.quantiles.shape == (0, 2, 1)
    assert result.forecast.quantile_levels == []

    artifact_bytes = store.read_artifact(job.run_id, job.job_id, name="forecast.json")
    restored = forecast_result_from_artifact_bytes(artifact_bytes)
    assert restored.quantiles.shape == (0, 2, 1)
    assert restored.quantile_levels == []
    assert np.array_equal(restored.point, result.forecast.point)

    evaluation_request = build_evaluation_request(
        store,
        job.run_id,
        job.job_id,
        EvaluationTarget.from_window(window),
    )
    records = {record.metric_name: record for record in evaluate_request(evaluation_request)}

    assert records["mae"].status is MetricStatus.COMPUTED
    assert records["rmse"].status is MetricStatus.COMPUTED
    assert records["mae"].value == 1.5
    assert records["rmse"].value == np.sqrt(2.5)

    for metric_name in (
        "mean_pinball_loss",
        "mean_weighted_quantile_loss",
        "interval_coverage",
        "interval_width",
        "quantile_crossing_rate",
    ):
        record = records[metric_name]
        assert record.status is MetricStatus.NOT_APPLICABLE
        assert record.value is None
        assert record.sample_count == 0

    provider.close()
