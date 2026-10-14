from dataclasses import replace

import pandas as pd
import pytest

from tsfm_lab.benchmark import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentPlan,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.job import ModelRoute, RuntimePolicy
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _plan() -> ExperimentPlan:
    dataset_spec = DatasetSpec(
        dataset_id="integrity-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="rev-1",
    )
    task = ForecastTaskSpec(
        task_id="integrity-task",
        dataset=dataset_spec,
        horizon=1,
        context_length=2,
    )
    case = BenchmarkCaseSpec(
        case_id="integrity-case",
        task=task,
        protocol=RollingOriginProtocol.single_holdout(),
        evaluation_plan=EvaluationPlan(
            metrics=(MetricSpec.from_dict("mae"),),
            plan_name="mae-only",
        ),
    )
    benchmark = BenchmarkSpec(
        benchmark_id="integrity-benchmark",
        benchmark_version="1",
        cases=(case,),
    )
    experiment = ExperimentSpec(
        benchmark=benchmark,
        suts=(
            SystemUnderTestSpec(
                sut_id="model-a",
                model_route=ModelRoute.from_dict("model-a", model_id="model-a/v1"),
                runtime_policy=RuntimePolicy.from_dict("local-default"),
            ),
        ),
    )
    dataset = ForecastDataset(
        spec=dataset_spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=4, freq="h"),
                "y": [0.0, 1.0, 2.0, 3.0],
            }
        ),
    )
    return materialize_experiment_plan(experiment, {"integrity-case": dataset})


def test_experiment_plan_rejects_tampered_expected_job_identity():
    plan = _plan()
    tampered = replace(plan.cells[0], expected_job_id="0" * 64)

    with pytest.raises(ValueError, match="expected_job_id does not self-verify"):
        ExperimentPlan(experiment=plan.experiment, cells=(tampered,))


def test_experiment_plan_rejects_tampered_case_identity():
    plan = _plan()
    tampered = replace(plan.cells[0], benchmark_case_fingerprint="0" * 64)

    with pytest.raises(ValueError, match="benchmark-case identity mismatch"):
        ExperimentPlan(experiment=plan.experiment, cells=(tampered,))


def test_experiment_plan_identity_is_order_independent():
    dataset_spec = DatasetSpec(
        dataset_id="order-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="rev-1",
    )
    task = ForecastTaskSpec(
        task_id="order-task",
        dataset=dataset_spec,
        horizon=1,
        context_length=2,
    )
    case = BenchmarkCaseSpec(
        case_id="order-case",
        task=task,
        protocol=RollingOriginProtocol(num_origins=2),
        evaluation_plan=EvaluationPlan(
            metrics=(MetricSpec.from_dict("mae"),),
            plan_name="mae-only",
        ),
    )
    benchmark = BenchmarkSpec("order-benchmark", "1", (case,))
    experiment = ExperimentSpec(
        benchmark=benchmark,
        suts=(
            SystemUnderTestSpec(
                sut_id="model-a",
                model_route=ModelRoute.from_dict("model-a"),
            ),
        ),
    )
    dataset = ForecastDataset(
        spec=dataset_spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=5, freq="h"),
                "y": [0.0, 1.0, 2.0, 3.0, 4.0],
            }
        ),
    )
    plan = materialize_experiment_plan(experiment, {"order-case": dataset})
    reversed_plan = ExperimentPlan(
        experiment=experiment,
        cells=tuple(reversed(plan.cells)),
    )

    assert plan.plan_fingerprint == reversed_plan.plan_fingerprint
    assert plan.cells == reversed_plan.cells
