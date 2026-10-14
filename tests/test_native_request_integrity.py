"""Input visibility and result identity regressions; no checkpoint download."""

from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters.chronos2_direct import (
    Chronos2DirectForecaster,
    chronos2_request_payload,
)
from tsfm_lab.execution.adapter import ForecastAdapterSession
from tsfm_lab.execution.coordinator import ExecutionCoordinator
from tsfm_lab.execution.providers import InProcessProvider
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ForecastJob, ModelRoute
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.origin import ForecastOrigin


REVISION = "c" * 40


def _request():
    history = pd.DataFrame(
        {
            "z": [4.0, 5.0, 6.0, 7.0],
            "y": [1.0, 2.0, 3.0, 4.0],
            "observed": [10.0, 11.0, 777.0, 888.0],
            "calendar": [0.0, 1.0, 0.0, 1.0],
        }
    )
    available = pd.DataFrame(True, index=history.index, columns=history.columns)
    available.loc[2:, "observed"] = False
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(4),
        series_key=(),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="h",
        target_columns=("z", "y"),
        past_covariates=("observed",),
        future_covariates=("calendar",),
        static_feature_names=(),
        history=history,
        history_available=available,
        future_known=pd.DataFrame({"calendar": [0.0, 1.0]}),
        static_features={},
    )


class _NativePipeline:
    model_context_length = 8
    quantiles = [0.1, 0.5, 0.9]
    model = SimpleNamespace(config=SimpleNamespace(_commit_hash=REVISION))

    def predict_quantiles(
        self,
        *,
        inputs,
        prediction_length,
        quantile_levels,
        batch_size,
        context_length,
        cross_learning,
    ):
        self.inputs = inputs
        assert context_length == 4 and cross_learning is False
        median = np.repeat(inputs[0]["target"][:, -1:], prediction_length, axis=1)
        q = np.stack([median + level - 0.5 for level in quantile_levels], axis=-1)
        return [q], [median]


def _adapter():
    adapter = Chronos2DirectForecaster(revision=REVISION)
    adapter._pipeline = _NativePipeline()
    return adapter


def test_native_roles_order_and_mask_redaction():
    request = _request()
    adapter = _adapter()
    result = adapter.forecast_request(request)
    payload = adapter._pipeline.inputs[0]
    np.testing.assert_array_equal(payload["target"], request.history[["z", "y"]].to_numpy().T)
    assert tuple(payload["past_covariates"]) == ("observed", "calendar")
    assert tuple(payload["future_covariates"]) == ("calendar",)
    assert np.isnan(payload["past_covariates"]["observed"][-2:]).all()
    assert request.history.observed.iloc[-1] == 888.0  # input is not mutated
    assert result.feature_names == ["z", "y"]
    assert result.metadata["resolved_revision"] == REVISION
    assert result.semantics.uses_future_covariates


def test_masked_finite_values_cannot_change_backend_input_digest():
    first = _request()
    second = deepcopy(first)
    second.history.loc[2:, "observed"] = -999999.0
    adapter = _adapter()
    a = adapter.forecast_request(first)
    b = adapter.forecast_request(second)
    assert a.metadata["backend_input_sha256"] == b.metadata["backend_input_sha256"]
    np.testing.assert_array_equal(a.point, b.point)


@pytest.mark.parametrize("which", ["history", "future_known"])
def test_nonfinite_available_information_is_rejected(which):
    request = _request()
    getattr(request, which).iloc[0, 0] = np.inf
    with pytest.raises(ValueError, match="finite"):
        chronos2_request_payload(request)


def test_mask_index_misalignment_is_rejected():
    request = _request()
    with pytest.raises(ValueError, match="indexes must match"):
        replace(request, history_available=request.history_available.set_axis([4, 5, 6, 7]))


def test_native_point_only_keeps_empty_quantile_axis():
    request = replace(_request(), quantiles=())
    adapter = _adapter()

    # Upstream supports an empty subset; the fake emits the same layout.
    def predict(**kwargs):
        point = np.ones((2, 2), dtype=np.float32)
        return [np.empty((2, 2, 0), dtype=np.float32)], [point]

    adapter._pipeline.predict_quantiles = predict
    result = adapter.forecast_request(request)
    assert result.quantiles.shape == (0, 2, 2)


@pytest.mark.parametrize("violation", ["columns", "horizon", "quantiles"])
def test_native_result_identity_is_rejected_without_relabeling(violation):
    request = _request()
    result = _adapter().forecast_request(request)
    if violation == "columns":
        result.feature_names.reverse()
    elif violation == "horizon":
        result.point = result.point[:1]
        result.quantiles = result.quantiles[:, :1]
    else:
        result.quantile_levels = [0.2, 0.5, 0.8]
    fake = SimpleNamespace(
        load=lambda: fake, unload=lambda: None, forecast_request=lambda _: result
    )
    with ForecastAdapterSession(forecaster_factory=lambda *a, **k: fake) as session:
        with pytest.raises(ValueError, match="exactly match"):
            session.execute(request, ModelRoute.from_dict("external"))
    if violation == "columns":
        assert result.feature_names == ["y", "z"]


def test_job_owns_request_and_detects_mutation_before_provider(tmp_path):
    original = _request()
    job = ForecastJob("identity-check", original, ModelRoute.from_dict("chronos2_direct"))
    original.history.iloc[0, 0] = 12345.0
    assert job.request.history.iloc[0, 0] == 4.0
    store = FileRunStore(tmp_path)
    store.start_run(job.run_id)
    coordinator = ExecutionCoordinator(store, InProcessProvider())
    coordinator.schedule_job(job)
    job.request.history.iloc[0, 0] = 999.0
    try:
        with pytest.raises(RuntimeError, match="mutated after identity binding"):
            coordinator.execute_job(job)
        assert store.load_state(job.run_id).jobs[job.job_id].status is JobStatus.PENDING
    finally:
        coordinator.provider.close()


def test_checkpoint_mismatch_and_silent_truncation_fail_closed():
    adapter = _adapter()
    adapter.revision = "d" * 40
    with pytest.raises(ValueError, match="checkpoint revision"):
        adapter.forecast_request(_request())
    adapter.revision = REVISION
    adapter._pipeline.model_context_length = 3
    with pytest.raises(ValueError, match="silent truncation refused"):
        adapter.forecast_request(_request())


def test_mutating_preflight_is_rejected_before_loading_and_cannot_change_caller():
    request = _request()
    loads = []

    def validate(owned):
        owned.history.iloc[0, 0] = 1000.0

    fake = SimpleNamespace(
        validate_request=validate, load=lambda: loads.append(True), unload=lambda: None
    )
    with ForecastAdapterSession(forecaster_factory=lambda *a, **k: fake) as session:
        with pytest.raises(RuntimeError, match="during preflight"):
            session.execute(request, ModelRoute.from_dict("external"))
    assert request.history.iloc[0, 0] == 4.0
    assert not loads


@pytest.mark.parametrize("violation", ["columns", "request"])
def test_coordinator_rechecks_custom_provider_before_commit(tmp_path, violation):
    class CorruptProvider(InProcessProvider):
        def execute(self, job, context):
            result = super().execute(job, context)
            if violation == "columns":
                result.forecast.feature_names.reverse()
            else:
                job.request.history.iloc[0, 0] = 2000.0
            return result

    job = ForecastJob("provider-check", _request(), ModelRoute.from_dict("chronos2_direct"))
    store = FileRunStore(tmp_path)
    store.start_run(job.run_id)
    session = ForecastAdapterSession(forecaster_factory=lambda *a, **k: _adapter())
    provider = CorruptProvider(adapter_session=session)
    coordinator = ExecutionCoordinator(store, provider)
    coordinator.schedule_job(job)
    try:
        with pytest.raises((ValueError, RuntimeError)):
            coordinator.execute_job(job)
        state = store.load_state(job.run_id).jobs[job.job_id]
        assert state.status is JobStatus.FAILED
        assert not state.current_attempt_artifacts()
    finally:
        provider.close()
