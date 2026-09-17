from __future__ import annotations

from tsfm_lab.benchmark.control import ExperimentPlan
from tsfm_lab.execution.contracts import CancellationToken, ExecutionResult
from tsfm_lab.execution.coordinator import ExecutionCoordinator
from tsfm_lab.runtime.job import ForecastJob


def forecast_job_from_plan_cell(
    plan: ExperimentPlan,
    cell_id: str,
    *,
    run_id: str,
) -> ForecastJob:
    """Bind one frozen experiment-plan cell to a concrete run-local ForecastJob."""

    if not isinstance(plan, ExperimentPlan):
        raise TypeError("plan must be an ExperimentPlan.")
    if not isinstance(cell_id, str) or not cell_id:
        raise ValueError("cell_id must be a non-empty string.")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string.")

    cell = plan.cell_by_id(cell_id)
    sut = next(
        (sut for sut in plan.experiment.suts if sut.sut_id == cell.sut_id),
        None,
    )
    if sut is None:
        raise RuntimeError(f"plan cell references unknown SUT {cell.sut_id!r}.")

    job = ForecastJob(
        run_id=run_id.strip(),
        request=cell.request,
        model_route=sut.model_route,
        runtime_policy=sut.runtime_policy,
    )
    if job.job_id != cell.expected_job_id:
        raise RuntimeError("reconstructed ForecastJob does not match cell.expected_job_id.")
    return job


def execute_plan_cell(
    plan: ExperimentPlan,
    cell_id: str,
    *,
    run_id: str,
    coordinator: ExecutionCoordinator,
    cancellation_token: CancellationToken | None = None,
) -> ExecutionResult:
    """Schedule when absent, then execute one exact expected benchmark cell."""

    if not isinstance(coordinator, ExecutionCoordinator):
        raise TypeError("coordinator must be an ExecutionCoordinator.")

    job = forecast_job_from_plan_cell(plan, cell_id, run_id=run_id)
    state = coordinator.store.load_state(job.run_id)
    if job.job_id not in state.jobs:
        coordinator.schedule_job(job)
    return coordinator.execute_job(job, cancellation_token=cancellation_token)
