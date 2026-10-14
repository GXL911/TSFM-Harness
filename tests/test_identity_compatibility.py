import pandas as pd

from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.codec import canonical_request_json, forecast_request_fingerprint
from tsfm_lab.runtime.events import RunEvent, RunEventType
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.tasks.origin import ForecastOrigin


EXPECTED_REQUEST_FINGERPRINT = (
    "55612b2080ae4d03cfdaeafbd27fef13378b7c0bfafa8b9f3703aff212a19bd1"
)
EXPECTED_MODEL_ROUTE_FINGERPRINT = (
    "7a31cc7d27e3ee1985da36421da3f0e49698981818a05f21c8a07c79a8c3b260"
)
EXPECTED_RUNTIME_POLICY_FINGERPRINT = (
    "2eefc6a38ced4165a612ba8b2503c243c4f11777fc6fbd1875a9566ac88fab67"
)
EXPECTED_JOB_ID = (
    "0b5c47cf47cbfa19917e5139330696517a117712578feb69991c75bcff48a853"
)
EXPECTED_EVENT_ID = (
    "9d689673dc80e89785a42d171bd57745336f82c1084fac3fcd33e0ac628816b4"
)


def _request() -> ForecastRequest:
    return ForecastRequest(
        task_fingerprint="task-fingerprint-001",
        origin=ForecastOrigin(
            target_start_index=4,
            timestamp="2026-01-01T04:00:00",
            origin_id="origin-4",
        ),
        series_key=("DE",),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=("load",),
        future_covariates=("calendar",),
        static_feature_names=("zone",),
        history=pd.DataFrame(
            {
                "y": [1.0, 2.0, 3.0, 4.0],
                "load": [10.0, 11.0, float("nan"), float("nan")],
                "calendar": [20.0, 21.0, 22.0, 23.0],
            }
        ),
        history_available=pd.DataFrame(
            {
                "y": [True, True, True, True],
                "load": [True, True, False, False],
                "calendar": [True, True, True, True],
            },
            dtype=bool,
        ),
        future_known=pd.DataFrame({"calendar": [24.0, 25.0]}),
        static_features={"zone": "DE"},
    )


def test_runtime_canonicalization_keeps_frozen_v013_identities():
    request = _request()
    route = ModelRoute.from_dict(
        "chronos2_direct",
        model_id="amazon/chronos-2",
        adapter_kwargs={"device": "cpu"},
    )
    policy = RuntimePolicy.from_dict(
        "local-default",
        settings={"max_attempts": 2},
    )
    job = ForecastJob(
        run_id="run-identity-regression",
        request=request,
        model_route=route,
        runtime_policy=policy,
    )

    assert forecast_request_fingerprint(request) == EXPECTED_REQUEST_FINGERPRINT
    assert route.fingerprint() == EXPECTED_MODEL_ROUTE_FINGERPRINT
    assert policy.fingerprint() == EXPECTED_RUNTIME_POLICY_FINGERPRINT
    assert job.job_id == EXPECTED_JOB_ID
    assert canonical_request_json(request).encode("utf-8")


def test_run_event_identity_keeps_frozen_v013_bytes_semantics():
    event = RunEvent.create(
        sequence=1,
        run_id="run-001",
        event_type=RunEventType.RUN_STARTED,
        payload={"purpose": "test"},
        occurred_at_utc="2026-09-17T00:00:00+08:00",
    )

    assert event.occurred_at_utc == "2026-09-16T16:00:00Z"
    assert event.event_id == EXPECTED_EVENT_ID
