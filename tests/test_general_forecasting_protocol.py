from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.contracts import (
    forecast_protocol_fingerprint,
    forecast_protocol_payload,
)
from tsfm_lab.protocol.plan import materialize_request_plan
from tsfm_lab.protocol.runtime import iter_requests
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


@dataclass(frozen=True)
class ExplicitOriginProtocol:
    """Tiny non-rolling protocol used to prove the generic structural seam."""

    indices: tuple[int, ...]

    def identity_payload(self) -> dict[str, Any]:
        return {"kind": "explicit_origin_indices", "indices": list(self.indices)}

    def enumerate_origins(
        self,
        task: ForecastTaskSpec,
        *,
        total_length: int,
    ) -> tuple[ForecastOrigin, ...]:
        origins = tuple(
            ForecastOrigin(target_start_index=index, origin_id=f"explicit-{index}")
            for index in self.indices
        )
        for origin in origins:
            task.validate_origin(origin, total_length=total_length)
        return origins


def _dataset_and_task() -> tuple[ForecastDataset, ForecastTaskSpec]:
    spec = DatasetSpec(
        dataset_id="generic-protocol-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="generic-protocol-v1",
    )
    dataset = ForecastDataset(
        spec=spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=8, freq="h"),
                "y": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0],
            }
        ),
    )
    task = ForecastTaskSpec(
        task_id="generic-protocol-task",
        dataset=spec,
        horizon=1,
        context_length=2,
        quantiles=(),
    )
    return dataset, task


def test_protocol_runtime_accepts_non_rolling_structural_protocol() -> None:
    dataset, task = _dataset_and_task()
    protocol = ExplicitOriginProtocol((3, 6))

    requests = tuple(iter_requests(dataset, task, protocol))

    assert [request.origin.target_start_index for request in requests] == [3, 6]
    assert [request.origin.origin_id for request in requests] == ["explicit-3", "explicit-6"]
    assert all(request.quantiles == () for request in requests)


def test_request_plan_freezes_protocol_identity_and_complete_request_set() -> None:
    dataset, task = _dataset_and_task()
    protocol = ExplicitOriginProtocol((3, 6))

    plan = materialize_request_plan(dataset, task, protocol)

    assert plan.protocol_payload == {
        "kind": "explicit_origin_indices",
        "indices": [3, 6],
    }
    assert plan.protocol_fingerprint == forecast_protocol_fingerprint(protocol)
    assert plan.protocol_payload == forecast_protocol_payload(protocol)
    assert [request.origin.target_start_index for request in plan.requests] == [3, 6]


def test_benchmark_control_plane_no_longer_requires_rolling_origin_protocol() -> None:
    dataset, task = _dataset_and_task()
    case = BenchmarkCaseSpec(
        case_id="explicit-case",
        task=task,
        protocol=ExplicitOriginProtocol((3, 6)),
        evaluation_plan=EvaluationPlan(
            metrics=(MetricSpec.from_dict("mae"),),
            plan_name="mae-only",
        ),
    )
    benchmark = BenchmarkSpec(
        benchmark_id="generic-protocol-benchmark",
        benchmark_version="1",
        cases=(case,),
    )
    experiment = ExperimentSpec(
        benchmark=benchmark,
        suts=(
            SystemUnderTestSpec(
                sut_id="last-value",
                model_route=ModelRoute.from_dict("last_value"),
            ),
        ),
    )

    plan = materialize_experiment_plan(experiment, {case.case_id: dataset})

    assert len(plan.cells) == 2
    assert {
        cell.origin_target_start_index for cell in plan.cells
    } == {3, 6}
    assert all(cell.task_fingerprint == task.fingerprint() for cell in plan.cells)


def test_protocol_semantic_change_changes_benchmark_identity() -> None:
    _, task = _dataset_and_task()
    evaluation_plan = EvaluationPlan(
        metrics=(MetricSpec.from_dict("mae"),),
        plan_name="mae-only",
    )
    first = BenchmarkCaseSpec(
        case_id="explicit-case",
        task=task,
        protocol=ExplicitOriginProtocol((3, 6)),
        evaluation_plan=evaluation_plan,
    )
    second = BenchmarkCaseSpec(
        case_id="explicit-case",
        task=task,
        protocol=ExplicitOriginProtocol((3, 7)),
        evaluation_plan=evaluation_plan,
    )

    assert first.protocol_fingerprint != second.protocol_fingerprint
    assert first.fingerprint() != second.fingerprint()
