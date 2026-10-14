import numpy as np
import pandas as pd
import pytest

from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)
from tsfm_lab.evaluation.aggregation import (
    AggregationMode,
    aggregate_metric_records,
)
from tsfm_lab.evaluation.artifacts import (
    forecast_result_artifact_bytes,
    forecast_result_from_artifact_bytes,
)
from tsfm_lab.evaluation.contracts import (
    EvaluationTarget,
    build_evaluation_request,
)
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.records import MetricRecord
from tsfm_lab.evaluation.evidence import (
    EvaluationEvidence,
    build_evaluation_evidence,
)
from tsfm_lab.evaluation.plan import MetricSpec, default_evaluation_plan
from tsfm_lab.evaluation.records import (
    MetricFamily,
    MetricStatus,
    ReductionKind,
    finalize_reduction,
)
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.origin import ForecastOrigin

SEMANTICS = ForecastSemantics(
    input_layout=InputLayout.FEATURE_AS_ITEM,
    cross_feature_semantics=CrossFeatureSemantics.SHARED_MODEL_INDEPENDENT,
    uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
    uses_future_covariates=False,
)


def _forecast_result(
    *,
    point_offset: float = 0.0,
    quantile_levels: tuple[float, ...] = (0.1, 0.5, 0.9),
) -> ForecastResult:
    point = np.array([[1.0], [2.0]], dtype=np.float32) + point_offset
    quantile_slices = []
    for quantile in quantile_levels:
        offset = (quantile - 0.5) * 2.5
        quantile_slices.append(point + offset)
    quantiles = np.stack(quantile_slices, axis=0).astype(np.float32)
    return ForecastResult(
        point=point,
        quantiles=quantiles,
        quantile_levels=list(quantile_levels),
        model_name="dummy",
        feature_names=["y"],
        point_kind=PointKind.BACKEND_MEAN,
        semantics=SEMANTICS,
        metadata={"checkpoint": "dummy/v1", "seed": np.int64(7)},
    )


def _request() -> ForecastRequest:
    return ForecastRequest(
        task_fingerprint="task-fingerprint-001",
        origin=ForecastOrigin(
            target_start_index=3,
            timestamp="2026-01-01T03:00:00",
            origin_id="origin-3",
        ),
        series_key=("DE",),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame({"y": [0.0, 0.5, 1.0]}),
        history_available=pd.DataFrame({"y": [True, True, True]}, dtype=bool),
        future_known=pd.DataFrame(index=[3, 4]),
        static_features={},
    )


def _job(run_id: str = "run-eval") -> ForecastJob:
    return ForecastJob(
        run_id=run_id,
        request=_request(),
        model_route=ModelRoute.from_dict("dummy", model_id="dummy/v1"),
        runtime_policy=RuntimePolicy.from_dict("local-default"),
    )


def _target() -> EvaluationTarget:
    request = _request()
    return EvaluationTarget(
        task_fingerprint=request.task_fingerprint,
        origin=request.origin,
        series_key=request.series_key,
        feature_names=("y",),
        values=np.array([[1.0], [3.0]], dtype=np.float64),
    )


def _commit_forecast(
    store: FileRunStore,
    job: ForecastJob,
    result: ForecastResult,
) -> None:
    store.start_run(job.run_id)
    store.schedule_job(job)
    store.start_job(job.run_id, job.job_id)
    store.record_forecast_completed(job.run_id, job.job_id)
    store.commit_artifact(
        job.run_id,
        job.job_id,
        name="forecast.json",
        data=forecast_result_artifact_bytes(result),
    )
    store.commit_job(job.run_id, job.job_id)


def _evaluation_request(tmp_path, *, run_id: str = "run-eval", result=None):
    store = FileRunStore(tmp_path / "runs")
    job = _job(run_id)
    if result is not None:
        from dataclasses import replace
        job = replace(job, request=replace(job.request, quantiles=tuple(result.quantile_levels)))
    _commit_forecast(store, job, result or _forecast_result())
    request = build_evaluation_request(store, job.run_id, job.job_id, _target())
    return request, job


def test_metric_record_replay_rejects_identity_tampering(tmp_path):
    request, _ = _evaluation_request(tmp_path)
    record = evaluate_request(request)[0]
    raw = record.to_dict()
    assert MetricRecord.from_dict(raw).to_dict() == raw
    raw["dimensions"] = {"tampered": True}
    with pytest.raises(ValueError, match="identity mismatch"):
        MetricRecord.from_dict(raw)


def test_forecast_artifact_is_deterministic_and_round_trippable():
    result = _forecast_result()
    first = forecast_result_artifact_bytes(result)
    second = forecast_result_artifact_bytes(result)

    assert first == second
    restored = forecast_result_from_artifact_bytes(first)
    assert restored.point.dtype == result.point.dtype
    assert restored.quantiles.dtype == result.quantiles.dtype
    assert np.array_equal(restored.point, result.point)
    assert np.array_equal(restored.quantiles, result.quantiles)
    assert restored.point_kind is result.point_kind
    assert restored.semantics == result.semantics
    assert restored.metadata == {"checkpoint": "dummy/v1", "seed": 7}


def test_evaluation_requires_committed_forecast_job(tmp_path):
    store = FileRunStore(tmp_path / "runs")
    job = _job()
    store.start_run(job.run_id)
    store.schedule_job(job)

    with pytest.raises(ValueError, match="durably committed"):
        build_evaluation_request(store, job.run_id, job.job_id, _target())


def test_committed_forecast_flows_to_identity_rich_metric_records(tmp_path):
    evaluation_request, job = _evaluation_request(tmp_path)
    plan = default_evaluation_plan()
    records = evaluate_request(evaluation_request, plan)

    assert {record.metric_name for record in records} == {
        "mae",
        "rmse",
        "mean_pinball_loss",
        "mean_weighted_quantile_loss",
        "interval_coverage",
        "interval_width",
        "quantile_crossing_rate",
    }
    by_name = {record.metric_name: record for record in records}
    assert by_name["mae"].value == pytest.approx(0.5)
    assert by_name["rmse"].value == pytest.approx(np.sqrt(0.5))
    assert by_name["mean_pinball_loss"].value == pytest.approx(0.15)
    assert by_name["mean_weighted_quantile_loss"].value == pytest.approx(0.15)
    assert by_name["mean_weighted_quantile_loss"].reduction is ReductionKind.RATIO
    assert by_name["interval_coverage"].value == pytest.approx(1.0)
    assert by_name["interval_width"].value == pytest.approx(2.0)
    assert by_name["quantile_crossing_rate"].value == pytest.approx(0.0)
    assert by_name["rmse"].numerator == pytest.approx(1.0)
    assert by_name["rmse"].normalizer == pytest.approx(2.0)
    assert by_name["rmse"].sample_count == 2
    assert all(record.status is MetricStatus.COMPUTED for record in records)
    assert evaluation_request.forecast_request.task_fingerprint == job.request.task_fingerprint

    plan_specs = {spec.name: spec for spec in plan.metrics}
    for record in records:
        assert record.run_id == job.run_id
        assert record.job_id == job.job_id
        assert record.task_fingerprint == job.request.task_fingerprint
        assert record.request_fingerprint == job.request_fingerprint
        assert (
            record.forecast_artifact_sha256
            == evaluation_request.forecast_artifact_sha256
        )
        assert record.target_fingerprint == evaluation_request.target_fingerprint
        assert record.metric_spec_fingerprint == plan_specs[record.metric_name].fingerprint()


def test_missing_interval_quantiles_are_explicit_not_applicable_evidence(tmp_path):
    request, _ = _evaluation_request(
        tmp_path,
        run_id="run-no-interval",
        result=_forecast_result(quantile_levels=(0.2, 0.5, 0.8)),
    )
    records = {record.metric_name: record for record in evaluate_request(request)}

    assert records["mean_pinball_loss"].status is MetricStatus.COMPUTED
    assert records["mean_weighted_quantile_loss"].status is MetricStatus.COMPUTED
    for metric_name in ("interval_coverage", "interval_width"):
        record = records[metric_name]
        assert record.status is MetricStatus.NOT_APPLICABLE
        assert record.value is None
        assert record.numerator is None
        assert record.normalizer is None
        assert record.sample_count == 0
        assert record.reduction is ReductionKind.NONE
        assert "required interval quantiles" in record.reason


def test_evaluation_plan_fingerprint_tracks_metric_configuration():
    one = default_evaluation_plan(mase_seasonality=1)
    two = default_evaluation_plan(mase_seasonality=2)

    assert one.fingerprint() != two.fingerprint()
    assert one.fingerprint() == default_evaluation_plan(mase_seasonality=1).fingerprint()


def test_mase_uses_persisted_history_and_explicit_seasonality(tmp_path):
    request, _ = _evaluation_request(tmp_path, run_id="run-mase")
    plan = default_evaluation_plan(mase_seasonality=1)
    records = {record.metric_name: record for record in evaluate_request(request, plan)}

    mase = records["mase"]
    assert mase.status is MetricStatus.COMPUTED
    assert mase.value == pytest.approx(1.0)
    assert mase.dimensions["seasonality"] == 1
    assert mase.sample_count == 2


def test_mase_reports_not_applicable_when_history_is_too_short(tmp_path):
    request, _ = _evaluation_request(tmp_path, run_id="run-mase-short")
    plan = default_evaluation_plan(mase_seasonality=3)
    records = {record.metric_name: record for record in evaluate_request(request, plan)}

    mase = records["mase"]
    assert mase.status is MetricStatus.NOT_APPLICABLE
    assert "more history rows" in mase.reason


def _rmse_spec() -> MetricSpec:
    return MetricSpec.from_dict("rmse")


def _rmse_record(
    *,
    job_id: str,
    origin_index: int,
    squared_numerator: float,
    normalizer: float,
    sample_count: int,
    feature_name: str = "y",
) -> MetricRecord:
    origin = ForecastOrigin(
        target_start_index=origin_index,
        origin_id=f"origin-{origin_index}",
    )
    spec = _rmse_spec()
    value = finalize_reduction(
        ReductionKind.ROOT_MEAN,
        numerator=squared_numerator,
        normalizer=normalizer,
    )
    return MetricRecord(
        run_id="run-aggregate",
        job_id=job_id,
        task_fingerprint="task-1",
        request_fingerprint=f"request-{job_id}",
        model_route_fingerprint="model-route-1",
        runtime_policy_fingerprint="policy-1",
        target_fingerprint=f"target-{job_id}",
        forecast_artifact_sha256="a" * 64,
        series_key=("DE",),
        origin=origin,
        metric_name="rmse",
        metric_spec_fingerprint=spec.fingerprint(),
        metric_version=spec.version,
        family=MetricFamily.POINT_ACCURACY,
        value=value,
        numerator=squared_numerator,
        normalizer=normalizer,
        sample_count=sample_count,
        reduction=ReductionKind.ROOT_MEAN,
        dimensions={"feature_names": [feature_name]},
    )


def _not_applicable_rmse_record() -> MetricRecord:
    spec = _rmse_spec()
    return MetricRecord(
        run_id="run-aggregate",
        job_id="job-na",
        task_fingerprint="task-1",
        request_fingerprint="request-job-na",
        model_route_fingerprint="model-route-1",
        runtime_policy_fingerprint="policy-1",
        target_fingerprint="target-job-na",
        forecast_artifact_sha256="b" * 64,
        series_key=("DE",),
        origin=ForecastOrigin(target_start_index=30, origin_id="origin-30"),
        metric_name="rmse",
        metric_spec_fingerprint=spec.fingerprint(),
        metric_version=spec.version,
        family=MetricFamily.POINT_ACCURACY,
        value=None,
        numerator=None,
        normalizer=None,
        sample_count=0,
        reduction=ReductionKind.NONE,
        status=MetricStatus.NOT_APPLICABLE,
        reason="synthetic non-applicability for aggregation contract test.",
        dimensions={"feature_names": ["y"]},
    )


def test_float_aggregation_keeps_small_terms_on_all_supported_python_versions():
    records = [
        _rmse_record(
            job_id=f"job-{index}",
            origin_index=index + 1,
            squared_numerator=numerator,
            normalizer=1.0,
            sample_count=1,
        )
        for index, numerator in enumerate((1e16, 1.0, 1.0))
    ]
    aggregate = aggregate_metric_records(records)[0]
    assert aggregate.numerator == 10000000000000002.0
    assert aggregate.normalizer == 3.0
    assert aggregate_metric_records(list(reversed(records)))[0] == aggregate


def test_micro_rmse_uses_sufficient_statistics_not_mean_of_rmse():
    first = _rmse_record(
        job_id="job-a",
        origin_index=10,
        squared_numerator=4.0,
        normalizer=1.0,
        sample_count=1,
    )
    second = _rmse_record(
        job_id="job-b",
        origin_index=20,
        squared_numerator=0.0,
        normalizer=9.0,
        sample_count=9,
    )

    micro = aggregate_metric_records([first, second], mode=AggregationMode.MICRO)[0]
    macro = aggregate_metric_records([first, second], mode=AggregationMode.MACRO)[0]

    assert micro.value == pytest.approx(np.sqrt(4.0 / 10.0))
    assert micro.numerator == pytest.approx(4.0)
    assert micro.normalizer == pytest.approx(10.0)
    assert micro.sample_count == 10
    assert micro.record_count == 2
    assert macro.value == pytest.approx(1.0)
    assert macro.value != pytest.approx(micro.value)


def test_ratio_reduction_uses_additive_normalizer():
    assert finalize_reduction(
        ReductionKind.RATIO,
        numerator=6.0,
        normalizer=3.0,
    ) == pytest.approx(2.0)


def test_aggregation_rejects_different_metric_dimensions():
    first = _rmse_record(
        job_id="job-a",
        origin_index=10,
        squared_numerator=1.0,
        normalizer=1.0,
        sample_count=1,
    )
    second = _rmse_record(
        job_id="job-b",
        origin_index=20,
        squared_numerator=1.0,
        normalizer=1.0,
        sample_count=1,
        feature_name="other",
    )

    with pytest.raises(ValueError, match="different metric dimensions"):
        aggregate_metric_records([first, second])


def test_aggregation_rejects_different_metric_specs():
    first = _rmse_record(
        job_id="job-a",
        origin_index=10,
        squared_numerator=1.0,
        normalizer=1.0,
        sample_count=1,
    )
    other_spec = MetricSpec.from_dict("rmse", params={"synthetic": True})
    second = MetricRecord(
        run_id="run-aggregate",
        job_id="job-b",
        task_fingerprint="task-1",
        request_fingerprint="request-job-b",
        model_route_fingerprint="model-route-1",
        runtime_policy_fingerprint="policy-1",
        target_fingerprint="target-job-b",
        forecast_artifact_sha256="a" * 64,
        series_key=("DE",),
        origin=ForecastOrigin(target_start_index=20, origin_id="origin-20"),
        metric_name="rmse",
        metric_spec_fingerprint=other_spec.fingerprint(),
        metric_version=other_spec.version,
        family=MetricFamily.POINT_ACCURACY,
        value=1.0,
        numerator=1.0,
        normalizer=1.0,
        sample_count=1,
        reduction=ReductionKind.ROOT_MEAN,
        dimensions={"feature_names": ["y"]},
    )

    aggregates = aggregate_metric_records([first, second])
    assert len(aggregates) == 2


def test_aggregation_requires_explicit_filtering_of_noncomputed_records():
    computed = _rmse_record(
        job_id="job-a",
        origin_index=10,
        squared_numerator=1.0,
        normalizer=1.0,
        sample_count=1,
    )
    not_applicable = _not_applicable_rmse_record()

    with pytest.raises(ValueError, match="filter non-computed evidence explicitly"):
        aggregate_metric_records([computed, not_applicable])


def test_evaluation_evidence_is_order_independent_and_closes_aggregate_refs():
    first = _rmse_record(
        job_id="job-a",
        origin_index=10,
        squared_numerator=4.0,
        normalizer=1.0,
        sample_count=1,
    )
    second = _rmse_record(
        job_id="job-b",
        origin_index=20,
        squared_numerator=0.0,
        normalizer=9.0,
        sample_count=9,
    )
    plan = default_evaluation_plan()
    aggregate = aggregate_metric_records([first, second])[0]

    evidence_a = EvaluationEvidence(
        run_id="run-aggregate",
        plan=plan,
        metric_records=(first, second),
        aggregate_records=(aggregate,),
    )
    evidence_b = EvaluationEvidence(
        run_id="run-aggregate",
        plan=plan,
        metric_records=(second, first),
        aggregate_records=(aggregate,),
    )

    assert evidence_a.to_bytes() == evidence_b.to_bytes()
    assert evidence_a.evidence_id == evidence_b.evidence_id
    assert evidence_a.plan_fingerprint == plan.fingerprint()


def test_build_evaluation_evidence_filters_not_applicable_only_for_aggregation():
    computed = _rmse_record(
        job_id="job-a",
        origin_index=10,
        squared_numerator=1.0,
        normalizer=1.0,
        sample_count=1,
    )
    not_applicable = _not_applicable_rmse_record()
    plan = default_evaluation_plan()

    evidence = build_evaluation_evidence(
        "run-aggregate",
        plan,
        (computed, not_applicable),
    )

    assert len(evidence.metric_records) == 2
    assert len(evidence.aggregate_records) == 1
    assert {record.status for record in evidence.metric_records} == {
        MetricStatus.COMPUTED,
        MetricStatus.NOT_APPLICABLE,
    }
