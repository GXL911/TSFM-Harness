"""Gate 0G: executable electricity-domain path into the frozen generic stack."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.adapters.capabilities import AdapterCapabilities, CapabilitySupport
from tsfm_lab.benchmark import (
    AcceptancePolicy,
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    evaluate_acceptance,
    execute_plan_cell,
    materialize_experiment_plan,
    resolve_experiment_evidence,
)
from tsfm_lab.benchmark.governance import (
    AcceptanceStatus,
    CellObservation,
    VerificationEvidenceRef,
)
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)
from tsfm_lab.domains.electricity import (
    ElectricityDayAheadDecision,
    build_electricity_dataset,
    electricity_snapshot_archive_fingerprint,
)
from tsfm_lab.domains.electricity.compile import compile_electricity_day_ahead_request
from tsfm_lab.evaluation import (
    EvaluationPlan,
    EvaluationTarget,
    MetricSpec,
    build_evaluation_evidence,
    build_evaluation_request,
    evaluate_request,
)
from tsfm_lab.evaluation.records import MetricStatus
from tsfm_lab.execution import ExecutionCoordinator, InProcessProvider
from tsfm_lab.execution.adapter import ForecastAdapterSession
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.dataset import DatasetSpec

_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "electricity_gate_0g.json"


def _fixture() -> tuple[dict[str, object], str]:
    raw = _FIXTURE_PATH.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    return payload, hashlib.sha256(raw).hexdigest()


def _spec(config: dict[str, object]) -> DatasetSpec:
    return DatasetSpec(
        dataset_id="gate-0g-de-lu",
        target_columns=("price",),
        past_covariates=("actual_load",),
        future_covariates=("load_forecast", "calendar"),
        static_features=("zone",),
        frequency=str(config["frequency"]),
        timezone=str(config["market_timezone"]),
        time_column="timestamp",
        series_id_columns=("series",),
    )


def _raw_case(
    case_name: str,
    *,
    safe_snapshots: bool = True,
) -> tuple[dict[str, object], pd.DataFrame, pd.DataFrame, str]:
    config, source_digest = _fixture()
    cases = config["cases"]
    assert isinstance(cases, dict)
    case = dict(cases[case_name])
    timezone = str(config["market_timezone"])
    frequency = str(config["frequency"])
    zone = str(config["bidding_zone"])
    cutoff = pd.Timestamp(case["cutoff"]).tz_convert("UTC")

    timestamps = pd.date_range(
        str(case["start"]),
        str(case["end"]),
        freq=frequency,
        tz=timezone,
        inclusive="left",
    )
    frame = pd.DataFrame(
        {
            "series": [zone] * len(timestamps),
            "timestamp": timestamps,
            "price": [50.0 + 0.01 * index for index in range(len(timestamps))],
            "actual_load": [40_000.0 + 2.0 * index for index in range(len(timestamps))],
            "load_forecast": [45_000.0 + index for index in range(len(timestamps))],
            "calendar": [float(ts.hour) + float(ts.minute) / 60.0 for ts in timestamps],
            "zone": [zone] * len(timestamps),
        }
    )

    snapshot_rows: list[dict[str, object]] = []
    for index, valid_time in enumerate(timestamps):
        value = 45_000.0 + index
        if safe_snapshots:
            snapshot_rows.append(
                {
                    "bidding_zone": zone,
                    "feature": "load_forecast",
                    "valid_time": valid_time,
                    "as_of": cutoff - pd.Timedelta(minutes=1),
                    "value": value,
                    "source_revision": f"safe-{case_name}-{index}",
                }
            )
        snapshot_rows.append(
            {
                "bidding_zone": zone,
                "feature": "load_forecast",
                "valid_time": valid_time,
                "as_of": cutoff + pd.Timedelta(minutes=1),
                "value": value + 10_000.0,
                "source_revision": f"late-{case_name}-{index}",
            }
        )
    return case, frame, pd.DataFrame(snapshot_rows), source_digest


def _bound_case(case_name: str, *, safe_snapshots: bool = True):
    config, _ = _fixture()
    case, frame, snapshots, source_digest = _raw_case(
        case_name,
        safe_snapshots=safe_snapshots,
    )
    archive_digest = electricity_snapshot_archive_fingerprint(snapshots)
    dataset, manifest = build_electricity_dataset(
        _spec(config),
        frame,
        source_artifact_digests=(source_digest,),
        semantic_input_digests=(archive_digest,),
    )
    decision = ElectricityDayAheadDecision.from_cutoff(
        bidding_zone=str(config["bidding_zone"]),
        delivery_day=str(case["delivery_day"]),
        market_timezone=str(config["market_timezone"]),
        information_cutoff=case["cutoff"],
    )
    return config, case, dataset, manifest, snapshots, decision


def _compile_case(case_name: str, *, safe_snapshots: bool = True):
    _, _, dataset, manifest, snapshots, decision = _bound_case(
        case_name,
        safe_snapshots=safe_snapshots,
    )
    compilation = compile_electricity_day_ahead_request(
        dataset,
        manifest,
        decision,
        base_task_id="gate-0g-day-ahead",
        series_key=("DE-LU",),
        snapshots=snapshots,
        snapshot_features=("load_forecast",),
        deterministic_future_features=("calendar",),
        observed_publication_delays={"actual_load": "15min"},
        context_length=96,
        quantiles=(),
    )
    return compilation, dataset, manifest


class _ElectricityRequestAwareDiagnostic(BaseZeroShotForecaster):
    model_name = "electricity_request_diagnostic"
    declared_capabilities = AdapterCapabilities(
        request_native=True,
        multiple_targets=CapabilitySupport.UNSUPPORTED,
        past_covariates=CapabilitySupport.SUPPORTED,
        future_covariates=CapabilitySupport.SUPPORTED,
        static_features=CapabilitySupport.SUPPORTED,
        history_availability_mask=CapabilitySupport.SUPPORTED,
        joint_multi_series=CapabilitySupport.UNSUPPORTED,
        point_only=CapabilitySupport.SUPPORTED,
        quantile_forecast=CapabilitySupport.UNSUPPORTED,
    )

    def forecast(self, X, quantiles, pred_len):
        raise AssertionError("Gate 0G must use forecast_request(), not the legacy matrix seam.")

    def forecast_request(self, request: ForecastRequest) -> ForecastResult:
        assert request.past_covariates == ("actual_load",)
        assert request.future_covariates == ("load_forecast", "calendar")
        assert request.static_features == {"zone": "DE-LU"}
        assert request.history_available["actual_load"].eq(False).any()
        assert request.quantiles == ()

        future_load = request.future_known["load_forecast"].to_numpy(dtype=np.float32)
        calendar = request.future_known["calendar"].to_numpy(dtype=np.float32)
        point = (future_load / 1_000.0 + calendar * 0.05).reshape(-1, 1).astype(np.float32)
        return ForecastResult(
            point=point,
            quantiles=np.empty((0, request.horizon, 1), dtype=np.float32),
            quantile_levels=[],
            model_name=self.model_name,
            feature_names=list(request.target_columns),
            point_kind=PointKind.BACKEND_MEAN,
            semantics=ForecastSemantics(
                input_layout=InputLayout.TARGET_COVARIATE_TABLE,
                cross_feature_semantics=CrossFeatureSemantics.RULE_INDEPENDENT,
                uncertainty_source=UncertaintySource.POINT_ONLY,
                uses_future_covariates=True,
            ),
            metadata={"gate": "0G", "diagnostic_only": True},
        )


def _diagnostic_factory(model_name: str, **kwargs):
    assert model_name == _ElectricityRequestAwareDiagnostic.model_name
    assert kwargs == {}
    return _ElectricityRequestAwareDiagnostic()


def test_electricity_gate_0g_closes_domain_to_acceptance_path(tmp_path: Path) -> None:
    compilation, dataset, manifest = _compile_case("normal")
    assert compilation.task.horizon == 96
    assert manifest.source_artifact_digests
    assert manifest.semantic_input_digests == (compilation.snapshot_archive_sha256,)

    evaluation_plan = EvaluationPlan(
        metrics=(MetricSpec.from_dict("mae"), MetricSpec.from_dict("rmse")),
        plan_name="gate-0g-point-metrics",
    )
    case = BenchmarkCaseSpec(
        case_id="gate-0g-normal-day",
        task=compilation.task,
        protocol=RollingOriginProtocol.single_holdout(),
        evaluation_plan=evaluation_plan,
    )
    benchmark = BenchmarkSpec(
        benchmark_id="gate-0g-electricity",
        benchmark_version="1",
        cases=(case,),
    )
    route = ModelRoute.from_dict(_ElectricityRequestAwareDiagnostic.model_name)
    experiment = ExperimentSpec(
        benchmark=benchmark,
        suts=(SystemUnderTestSpec(sut_id="diagnostic", model_route=route),),
    )
    plan = materialize_experiment_plan(experiment, {case.case_id: dataset})
    assert len(plan.cells) == 1
    cell = plan.cells[0]

    assert forecast_request_fingerprint(cell.request) == forecast_request_fingerprint(
        compilation.request
    )
    assert cell.request.task_fingerprint == compilation.task.fingerprint()
    assert cell.request.origin == compilation.request.origin

    run_id = "gate-0g-run"
    store = FileRunStore(tmp_path / "runs")
    store.start_run(run_id)
    session = ForecastAdapterSession(
        forecaster_factory=_diagnostic_factory,
        session_id="gate-0g-provider-session",
    )
    provider = InProcessProvider(adapter_session=session)
    coordinator = ExecutionCoordinator(store, provider)
    try:
        execution_result = execute_plan_cell(
            plan,
            cell.cell_id,
            run_id=run_id,
            coordinator=coordinator,
        )
    finally:
        provider.close()

    state = store.load_state(run_id)
    assert state.jobs[cell.expected_job_id].status is JobStatus.COMMITTED
    assert execution_result.forecast.feature_names == ["price"]
    assert execution_result.forecast.quantiles.shape == (0, 96, 1)
    execution_metadata = json.loads(execution_result.metadata_json)
    assert execution_metadata["adapter_session"]["session_id"] == "gate-0g-provider-session"

    evaluation_request = build_evaluation_request(
        store,
        run_id,
        cell.expected_job_id,
        EvaluationTarget.from_window(compilation.window),
    )
    metric_records = evaluate_request(evaluation_request, plan=evaluation_plan)
    assert {record.metric_name for record in metric_records} == {"mae", "rmse"}
    assert all(record.status is MetricStatus.COMPUTED for record in metric_records)
    assert all(record.value is not None and np.isfinite(record.value) for record in metric_records)

    evaluation_evidence = build_evaluation_evidence(
        run_id,
        evaluation_plan,
        metric_records,
    )
    cutoff_evidence = VerificationEvidenceRef(
        evidence_kind="electricity_cutoff_safe_snapshots",
        evidence_id=compilation.snapshot_selection_sha256,
        status="passed",
    )
    experiment_evidence = resolve_experiment_evidence(
        plan,
        {
            cell.cell_id: CellObservation(
                run_id=run_id,
                job_id=cell.expected_job_id,
                job_status=JobStatus.COMMITTED,
                evaluation_evidence=evaluation_evidence,
            )
        },
        verification_evidence=(cutoff_evidence,),
    )
    report = evaluate_acceptance(
        plan,
        experiment_evidence,
        AcceptancePolicy(
            policy_name="gate-0g",
            version="1",
            required_verification_kinds=("electricity_cutoff_safe_snapshots",),
        ),
    )

    assert experiment_evidence.completeness_summary["evaluated"] == 1
    assert report.status is AcceptanceStatus.ACCEPTED
    assert report.reasons == ()
    assert dict(report.checks) == {
        "all_cells_evaluated": True,
        "required_metrics_computed": True,
        "verification:electricity_cutoff_safe_snapshots": True,
    }


@pytest.mark.parametrize(
    ("case_name", "expected_horizon"),
    (("dst_short", 92), ("dst_long", 100)),
)
def test_electricity_gate_0g_preserves_dst_market_day_horizons(
    case_name: str,
    expected_horizon: int,
) -> None:
    compilation, _, _ = _compile_case(case_name)
    assert compilation.task.horizon == expected_horizon
    assert compilation.request.horizon == expected_horizon
    assert len(compilation.window.evaluation_target) == expected_horizon
    assert len(compilation.selected_snapshots) == 96 + expected_horizon


def test_electricity_gate_0g_rejects_post_cutoff_only_exogenous_archive() -> None:
    _, _, dataset, manifest, snapshots, decision = _bound_case(
        "normal",
        safe_snapshots=False,
    )
    with pytest.raises(ValueError, match="no cutoff-safe snapshot"):
        compile_electricity_day_ahead_request(
            dataset,
            manifest,
            decision,
            base_task_id="gate-0g-day-ahead",
            series_key=("DE-LU",),
            snapshots=snapshots,
            snapshot_features=("load_forecast",),
            deterministic_future_features=("calendar",),
            observed_publication_delays={"actual_load": "15min"},
            context_length=96,
            quantiles=(),
        )


def test_electricity_gate_0g_rejects_missing_delivery_interval() -> None:
    config, _ = _fixture()
    _, frame, snapshots, source_digest = _raw_case("normal")
    broken = frame.drop(index=100).reset_index(drop=True)
    archive_digest = electricity_snapshot_archive_fingerprint(snapshots)

    with pytest.raises(ValueError, match="not contiguous"):
        build_electricity_dataset(
            _spec(config),
            broken,
            source_artifact_digests=(source_digest,),
            semantic_input_digests=(archive_digest,),
        )
