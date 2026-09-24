from __future__ import annotations

import hashlib
import json

import pandas as pd
import pytest

from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.domains.electricity import (
    ElectricityDayAheadDecision,
    build_electricity_dataset,
)
from tsfm_lab.domains.electricity.compile import compile_electricity_day_ahead_request
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.contracts import forecast_protocol_payload
from tsfm_lab.protocol.plan import ForecastRequestPlan
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _evaluation_plan() -> EvaluationPlan:
    return EvaluationPlan(metrics=(MetricSpec.from_dict("mae"),), plan_name="mae-only")


def _task_fingerprint(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _request(
    label: str,
    *,
    horizon: int,
    origin_index: int,
    history_offset: float = 0.0,
) -> ForecastRequest:
    history = pd.DataFrame(
        {"y": [history_offset + 1.0, history_offset + 2.0, history_offset + 3.0]}
    )
    return ForecastRequest(
        task_fingerprint=_task_fingerprint(label),
        origin=ForecastOrigin(
            target_start_index=origin_index,
            timestamp=f"2026-01-{origin_index:02d}T00:00:00+00:00",
            origin_id=f"origin-{origin_index}",
        ),
        series_key=("series-a",),
        horizon=horizon,
        quantiles=(),
        frequency="1h",
        target_columns=("y",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=history,
        history_available=pd.DataFrame({"y": [True, True, True]}, dtype=bool),
        future_known=pd.DataFrame(index=range(horizon)),
        static_features={},
    )


def _variable_plan(
    requests: tuple[ForecastRequest, ...] | None = None,
) -> ForecastRequestPlan:
    if requests is None:
        requests = (
            _request("task-short", horizon=2, origin_index=2),
            _request("task-normal", horizon=3, origin_index=3),
            _request("task-long", horizon=4, origin_index=4),
        )
    return ForecastRequestPlan.from_requests(
        protocol_payload={
            "kind": "synthetic_variable_horizon",
            "calendar": "physical-day",
        },
        requests=requests,
    )


def _sut(name: str) -> SystemUnderTestSpec:
    return SystemUnderTestSpec(
        sut_id=name,
        model_route=ModelRoute.from_dict(name),
    )


def _legacy_fixture() -> tuple[ForecastDataset, ForecastTaskSpec, RollingOriginProtocol]:
    spec = DatasetSpec(
        dataset_id="g4-legacy-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="g4-legacy-v1",
    )
    dataset = ForecastDataset(
        spec=spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=8, freq="h"),
                "y": [float(value) for value in range(8)],
            }
        ),
    )
    task = ForecastTaskSpec(
        task_id="g4-legacy-task",
        dataset=spec,
        horizon=2,
        context_length=3,
        quantiles=(),
    )
    protocol = RollingOriginProtocol(num_origins=1)
    return dataset, task, protocol


def test_legacy_case_identity_payload_and_fingerprint_remain_byte_semantic_compatible() -> None:
    _, task, protocol = _legacy_fixture()
    evaluation_plan = _evaluation_plan()
    case = BenchmarkCaseSpec(
        case_id="legacy-case",
        task=task,
        protocol=protocol,
        evaluation_plan=evaluation_plan,
    )

    expected = {
        "task": task.to_dict(),
        "task_fingerprint": task.fingerprint(),
        "protocol": forecast_protocol_payload(protocol),
        "protocol_fingerprint": case.protocol_fingerprint,
        "evaluation_plan": evaluation_plan.identity_payload(),
        "evaluation_plan_fingerprint": evaluation_plan.fingerprint(),
        "required_metric_spec_fingerprints": [
            evaluation_plan.metrics[0].fingerprint()
        ],
        "optional_metric_spec_fingerprints": [],
    }
    expected_json = json.dumps(
        expected,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    expected_fingerprint = hashlib.sha256(expected_json.encode("utf-8")).hexdigest()

    assert case.identity_payload() == expected
    assert case.fingerprint() == expected_fingerprint
    assert "request_plan" not in case.identity_payload()


def test_plan_native_case_identity_binds_membership_not_request_order() -> None:
    requests = _variable_plan().requests
    first = BenchmarkCaseSpec.from_request_plan(
        case_id="plan-case",
        request_plan=_variable_plan(requests),
        evaluation_plan=_evaluation_plan(),
    )
    second = BenchmarkCaseSpec.from_request_plan(
        case_id="plan-case",
        request_plan=_variable_plan(tuple(reversed(requests))),
        evaluation_plan=_evaluation_plan(),
    )

    expected_fingerprints = tuple(
        sorted(forecast_request_fingerprint(request) for request in requests)
    )
    assert first.request_fingerprints == expected_fingerprints
    assert first.fingerprint() == second.fingerprint()
    assert first.identity_payload()["request_plan"]["request_count"] == 3
    assert first.identity_payload()["request_plan"]["request_fingerprints"] == list(
        expected_fingerprints
    )


def test_plan_native_case_identity_changes_when_exact_request_payload_changes() -> None:
    base_requests = _variable_plan().requests
    changed_requests = (
        base_requests[0],
        base_requests[1],
        _request(
            "task-long",
            horizon=4,
            origin_index=4,
            history_offset=100.0,
        ),
    )
    base = BenchmarkCaseSpec.from_request_plan(
        case_id="plan-case",
        request_plan=_variable_plan(base_requests),
        evaluation_plan=_evaluation_plan(),
    )
    changed = BenchmarkCaseSpec.from_request_plan(
        case_id="plan-case",
        request_plan=_variable_plan(changed_requests),
        evaluation_plan=_evaluation_plan(),
    )

    assert base.fingerprint() != changed.fingerprint()


def test_plan_native_case_rejects_ambiguous_or_duplicate_denominator_truth() -> None:
    request_plan = _variable_plan()
    _, task, protocol = _legacy_fixture()

    with pytest.raises(ValueError, match="must not also declare task or protocol"):
        BenchmarkCaseSpec(
            case_id="ambiguous-case",
            task=task,
            protocol=protocol,
            evaluation_plan=_evaluation_plan(),
            request_plan=request_plan,
        )

    duplicate = ForecastRequestPlan.from_requests(
        protocol_payload={"kind": "duplicate-probe"},
        requests=(request_plan.requests[0], request_plan.requests[0]),
    )
    with pytest.raises(ValueError, match="duplicate semantic requests"):
        BenchmarkCaseSpec.from_request_plan(
            case_id="duplicate-case",
            request_plan=duplicate,
            evaluation_plan=_evaluation_plan(),
        )


def test_plan_native_materialization_preserves_mixed_task_horizons_without_dataset() -> None:
    request_plan = _variable_plan()
    case = BenchmarkCaseSpec.from_request_plan(
        case_id="plan-case",
        request_plan=request_plan,
        evaluation_plan=_evaluation_plan(),
    )
    benchmark = BenchmarkSpec(
        benchmark_id="g4-plan-native",
        benchmark_version="1",
        cases=(case,),
    )
    experiment = ExperimentSpec(
        benchmark=benchmark,
        suts=(_sut("model-a"), _sut("model-b")),
        repetitions=2,
    )

    plan = materialize_experiment_plan(experiment, {})

    assert len(plan.cells) == 12  # 3 requests x 2 SUTs x 2 repetitions
    assert {cell.request.horizon for cell in plan.cells} == {2, 3, 4}
    assert {cell.task_fingerprint for cell in plan.cells} == {
        request.task_fingerprint for request in request_plan.requests
    }
    assert all(cell.request_fingerprint in case.request_fingerprints for cell in plan.cells)


def test_mixed_legacy_and_plan_native_benchmark_requires_datasets_only_for_legacy_cases() -> None:
    dataset, task, protocol = _legacy_fixture()
    legacy_case = BenchmarkCaseSpec(
        case_id="legacy-case",
        task=task,
        protocol=protocol,
        evaluation_plan=_evaluation_plan(),
    )
    plan_case = BenchmarkCaseSpec.from_request_plan(
        case_id="plan-case",
        request_plan=_variable_plan(),
        evaluation_plan=_evaluation_plan(),
    )
    benchmark = BenchmarkSpec(
        benchmark_id="mixed-source-benchmark",
        benchmark_version="1",
        cases=(legacy_case, plan_case),
    )
    experiment = ExperimentSpec(
        benchmark=benchmark,
        suts=(_sut("model-a"),),
    )

    plan = materialize_experiment_plan(experiment, {"legacy-case": dataset})

    assert {cell.benchmark_case_id for cell in plan.cells} == {
        "legacy-case",
        "plan-case",
    }
    with pytest.raises(ValueError, match="exactly cover legacy benchmark cases"):
        materialize_experiment_plan(
            experiment,
            {"legacy-case": dataset, "plan-case": dataset},
        )


def _electricity_dataset() -> tuple[ForecastDataset, object]:
    spec = DatasetSpec(
        dataset_id="g4-de-lu-physical-day",
        target_columns=("price",),
        time_column="timestamp",
        frequency="1h",
        timezone="Europe/Berlin",
        series_id_columns=("series",),
    )
    timestamps = pd.date_range(
        "2026-03-28 00:00",
        "2026-10-26 00:00",
        freq="h",
        tz="Europe/Berlin",
        inclusive="left",
    )
    frame = pd.DataFrame(
        {
            "series": ["DE-LU"] * len(timestamps),
            "timestamp": timestamps,
            "price": [50.0 + index / 1000.0 for index in range(len(timestamps))],
        }
    )
    return build_electricity_dataset(spec, frame)


def _electricity_request(
    dataset: ForecastDataset,
    manifest: object,
    *,
    delivery_day: str,
    cutoff: str,
) -> ForecastRequest:
    decision = ElectricityDayAheadDecision.from_cutoff(
        bidding_zone="DE-LU",
        delivery_day=delivery_day,
        market_timezone="Europe/Berlin",
        information_cutoff=cutoff,
    )
    compilation = compile_electricity_day_ahead_request(
        dataset,
        manifest,
        decision,
        base_task_id="g4-de-lu-day-ahead",
        series_key=("DE-LU",),
        snapshot_features=(),
        deterministic_future_features=(),
        observed_publication_delays={},
        context_length=24,
        quantiles=(),
    )
    return compilation.request


def test_electricity_physical_days_survive_request_plan_benchmark_without_normalization() -> None:
    dataset, manifest = _electricity_dataset()
    requests = (
        _electricity_request(
            dataset,
            manifest,
            delivery_day="2026-03-29",
            cutoff="2026-03-28T12:00:00+01:00",
        ),
        _electricity_request(
            dataset,
            manifest,
            delivery_day="2026-04-01",
            cutoff="2026-03-31T12:00:00+02:00",
        ),
        _electricity_request(
            dataset,
            manifest,
            delivery_day="2026-10-25",
            cutoff="2026-10-24T12:00:00+02:00",
        ),
    )
    request_plan = ForecastRequestPlan.from_requests(
        protocol_payload={
            "kind": "electricity_physical_delivery_days",
            "market_timezone": "Europe/Berlin",
            "delivery_days": ["2026-03-29", "2026-04-01", "2026-10-25"],
        },
        requests=requests,
    )
    case = BenchmarkCaseSpec.from_request_plan(
        case_id="de-lu-hourly-physical-days",
        request_plan=request_plan,
        evaluation_plan=_evaluation_plan(),
    )
    experiment = ExperimentSpec(
        benchmark=BenchmarkSpec(
            benchmark_id="de-lu-g4-dst",
            benchmark_version="1",
            cases=(case,),
        ),
        suts=(
            SystemUnderTestSpec(
                sut_id="last-value",
                model_route=ModelRoute.from_dict("last_value"),
            ),
        ),
    )

    plan = materialize_experiment_plan(experiment, {})

    assert sorted(request.horizon for request in requests) == [23, 24, 25]
    assert sorted(cell.request.horizon for cell in plan.cells) == [23, 24, 25]
    assert len({request.task_fingerprint for request in requests}) == 3
    assert {cell.request_fingerprint for cell in plan.cells} == set(
        case.request_fingerprints
    )
