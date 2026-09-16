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
from tsfm_lab.evaluation.evidence import EvaluationEvidence
from tsfm_lab.evaluation.records import (
    MetricFamily,
    MetricRecord,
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
    store = FileRunStore(tmp_path / "runs")
    job = _job()
    _commit_forecast(store, job, _forecast_result())

    evaluation_request = build_evaluation_request(
        store,
        job.run_id,
        job.job_id,
        _target(),
    )
    records = evaluate_request(evaluation_request)

    assert {record.metric_name for record in records} == {
        "mae",
        "rmse",
        "mean_pinball_loss",
        "coverage_80",
        "width_80",
    }
    by_name = {record.metric_name: record for record in records}
    assert by_name["mae"].value == pytest.approx(0.5)
    assert by_name["rmse"].value == pytest.approx(np.sqrt(0.5))
    assert by_name["coverage_80"].value == pytest.approx(1.0)
    assert by_name["width_80"].value == pytest.approx(2.0)
    assert by_name["rmse"].numerator == pytest.approx(1.0)
    assert by_name["rmse"].normalizer == pytest.approx(2.0)
    assert by_name["rmse"].sample_count == 2
    assert all(record.status is MetricStatus.COMPUTED for record in records)
    assert evaluation_request.forecast_request.task_fingerprint == job.request.task_fingerprint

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


def test_missing_interval_quantiles_are_explicit_not_applicable_evidence(tmp_path):
    store = FileRunStore(tmp_path / "runs")
    job = _job("run-no-interval")
    _commit_forecast(
        store,
        job,
        _forecast_result(quantile_levels=(0.2, 0.5, 0.8)),
    )
    request = build_evaluation_request(store, job.run_id, job.job_id, _target())
    records = {record.metric_name: record for record in evaluate_request(request)}

    assert records["mean_pinball_loss"].status is MetricStatus.COMPUTED
    for metric_name in ("coverage_80", "width_80"):
        record = records[metric_name]
        assert record.status is MetricStatus.NOT_APPLICABLE
        assert record.value is None
        assert record.numerator is None
        assert record.normalizer is None
        assert record.sample_count == 0
        assert record.reduction is ReductionKind.NONE
        assert "required interval quantiles" in record.reason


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
        family=MetricFamily.POINT_ACCURACY,
        value=value,
        numerator=squared_numerator,
        normalizer=normalizer,
        sample_count=sample_count,
        reduction=ReductionKind.ROOT_MEAN,
        dimensions={"feature_names": [feature_name]},
    )


def _not_applicable_rmse_record() -> MetricRecord:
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
    aggregate = aggregate_metric_records([first, second])[0]

    evidence_a = EvaluationEvidence(
        run_id="run-aggregate",
        metric_records=(first, second),
        aggregate_records=(aggregate,),
    )
    evidence_b = EvaluationEvidence(
        run_id="run-aggregate",
        metric_records=(second, first),
        aggregate_records=(aggregate,),
    )

    assert evidence_a.to_bytes() == evidence_b.to_bytes()
    assert evidence_a.evidence_id == evidence_b.evidence_id
