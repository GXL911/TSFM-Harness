"""Pinned TimesFM 3 native target/covariate groups, independent of v2.5 route.

False history-mask cells become NaN before reaching upstream. The official
forecaster interpolates those NaNs; this is recorded as native preprocessing,
not claimed to be a learned missingness mask. One request is one joint group.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from tsfm_lab._internal.canonical import fingerprint_json
from tsfm_lab.adapters._common import build_adapter_result, prepare_forecast_input
from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)

MODEL_ID = "google/timesfm-3.0-pytorch"
REVISION = "43046b85ec22d584a13f8098c2ed39c889e129c2"
WEIGHTS_SHA256 = "a7592b0a8432baee54483254e5647856911ce69e09d09a9bb65904b2d98f17da"
CONFIG_SHA256 = "ff17bbc07b792c5a904cca265b8468579d736a4fe84981da25eb871b0a125bc6"
UPSTREAM_COMMIT = "e51928e27119cb17bebc005be2696b75e0a9e688"
SOURCE_SHA256 = "2f8ed2082d1572c47561086c8595cdaef470131b555d85eb7c9c2556251883aa"
DECILES = tuple(i / 10 for i in range(1, 10))
MAX_CONTEXT = 15360
PREDICT_OPTIONS = {
    "use_symmetric_averaging": False,
    "make_positive": False,
    "sort_quantiles": True,
    "use_znorm": False,
    "padding_mode": "none",
}


def timesfm3_request_payload(request):
    """Preserve roles, axes, horizon and visibility; no future target exists."""
    request.__post_init__()
    if request.static_feature_names:
        raise ValueError("TimesFM3 native requests do not support static features.")
    if len(request.history) > MAX_CONTEXT:
        raise ValueError("TimesFM3 native context limit exceeded; silent truncation refused.")
    if any(q not in DECILES for q in request.quantiles):
        raise ValueError("TimesFM3 supports only checkpoint deciles; interpolation refused.")
    history = request.history.to_numpy(dtype=np.float32, copy=True)
    visible = request.history_available.to_numpy(dtype=bool)
    if not np.isfinite(history[visible]).all():
        raise ValueError("available history must contain finite numeric values.")
    history[~visible] = np.nan
    targets, past = len(request.target_columns), len(request.past_covariates)
    if not visible[:, :targets].any(axis=0).all():
        raise ValueError("each target must have at least one available history value.")
    future = request.future_known.to_numpy(dtype=np.float32, copy=True)
    if not np.isfinite(future).all():
        raise ValueError("future_known must contain finite numeric values.")
    return {
        "context": history[:, :targets].T.copy(),
        "past_only_covariates": history[:, targets : targets + past].T.copy() if past else None,
        "past_future_covariates": np.concatenate(
            [history[:, targets + past :], future], axis=0
        ).T.copy()
        if request.future_covariates
        else None,
    }


def payload_document(payload):
    return {
        name: None
        if array is None
        else [[float(v) if np.isfinite(v) else None for v in row] for row in array]
        for name, array in payload.items()
    }


def _file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_backend(model_id, revision, weights_sha256, device):
    # All heavyweight imports stay behind the session's lazy load boundary.
    import timesfm3
    from huggingface_hub import snapshot_download
    from timesfm3 import TimesFM3Forecaster

    root = Path(timesfm3.__file__).parent
    source_digest = fingerprint_json(
        {
            p.relative_to(root).as_posix(): hashlib.sha256(
                p.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            for p in sorted(root.rglob("*.py"))
        }
    )
    if source_digest != SOURCE_SHA256:
        raise ValueError("TimesFM3 installed source differs from the pinned upstream source.")
    snapshot = Path(
        snapshot_download(
            model_id, revision=revision, allow_patterns=["config.json", "model.safetensors"]
        )
    )
    if snapshot.name != revision:
        raise ValueError("TimesFM3 resolved checkpoint revision differs from requested revision.")
    actual_weight_hash = _file_hash(snapshot / "model.safetensors")
    if actual_weight_hash != weights_sha256:
        raise ValueError("TimesFM3 checkpoint weights differ from the frozen SHA256.")
    if _file_hash(snapshot / "config.json") != CONFIG_SHA256:
        raise ValueError("TimesFM3 checkpoint config differs from the pinned configuration.")
    forecaster = TimesFM3Forecaster.from_pretrained(
        str(snapshot), device=device, per_core_batch_size=1, local_files_only=True
    )
    if (
        tuple(forecaster.config.quantiles) != DECILES
        or forecaster.config.median_quantile_index != 4
    ):
        raise ValueError("TimesFM3 checkpoint quantile/median axes differ from this route.")
    return forecaster, {
        "resolved_revision": snapshot.name,
        "weights_sha256": actual_weight_hash,
        "config_sha256": CONFIG_SHA256,
        "upstream_source_sha256": source_digest,
    }


def outputs_to_arrays(output, *, targets, horizon, quantiles):
    point = np.asarray(output.forecast, dtype=np.float32)
    if point.shape != (targets, horizon) or not np.isfinite(point).all():
        raise ValueError("TimesFM3 point output must be finite and exactly [F,H].")
    if quantiles:
        raw = np.asarray(output.quantiles, dtype=np.float32)
        if raw.shape != (targets, horizon, 9) or not np.isfinite(raw).all():
            raise ValueError("TimesFM3 quantile output must be finite and exactly [F,H,9].")
        if not np.array_equal(point, raw[:, :, 4]):
            raise ValueError("TimesFM3 point must equal its q0.5 median channel.")
        values = raw[:, :, [DECILES.index(q) for q in quantiles]].transpose(2, 1, 0)
    else:
        if output.quantiles is not None:
            raise ValueError("TimesFM3 point-only backend output must omit quantiles.")
        values = np.empty((0, horizon, targets), dtype=np.float32)
    return point.T.copy(), values.copy()


class TimesFM3NativeForecaster(BaseZeroShotForecaster):
    model_name = "timesfm3_native"

    def __init__(
        self, model_id=MODEL_ID, revision=REVISION, weights_sha256=WEIGHTS_SHA256, device="cpu"
    ):
        if (
            not isinstance(revision, str)
            or len(revision) != 40
            or any(c not in "0123456789abcdef" for c in revision)
        ):
            raise ValueError("TimesFM3 native requires a full pinned checkpoint revision.")
        if (
            not isinstance(weights_sha256, str)
            or len(weights_sha256) != 64
            or any(c not in "0123456789abcdef" for c in weights_sha256)
        ):
            raise ValueError("TimesFM3 native requires a pinned checkpoint SHA256.")
        self.model_id, self.revision = model_id, revision
        self.weights_sha256, self.device = weights_sha256, device
        self._forecaster = None
        self._binding = None

    def load(self):
        if self._forecaster is None:
            self._forecaster, self._binding = _load_backend(
                self.model_id, self.revision, self.weights_sha256, self.device
            )
        return self

    def unload(self):
        self._forecaster = self._binding = None

    def validate_request(self, request):
        super().validate_request(request)
        timesfm3_request_payload(request)

    def _forecast(self, payload, *, horizon, quantiles, names, unavailable):
        self.load()
        if payload["context"].shape[1] > self._forecaster.global_context:
            raise ValueError("TimesFM3 actual context limit exceeded; truncation refused.")
        output = self._forecaster.predict(
            **payload, horizon=horizon, return_quantiles=bool(quantiles), **PREDICT_OPTIONS
        )
        point, qs = outputs_to_arrays(
            output, targets=len(names), horizon=horizon, quantiles=quantiles
        )
        return build_adapter_result(
            point=point,
            quantiles=qs,
            quantile_levels=list(quantiles),
            model_name=self.model_name,
            feature_names=list(names),
            point_kind=PointKind.Q0_5_MEDIAN,
            semantics=ForecastSemantics(
                input_layout=InputLayout.TARGET_COVARIATE_TABLE,
                cross_feature_semantics=CrossFeatureSemantics.LEARNED_JOINT,
                uncertainty_source=UncertaintySource.NATIVE_QUANTILES
                if quantiles
                else UncertaintySource.POINT_ONLY,
                uses_future_covariates=payload["past_future_covariates"] is not None,
            ),
            backend="timesfm3",
            model_family="timesfm3",
            model_id=self.model_id,
            current_adapter_variant="native_joint_request",
            input_contract="one [target,past_only,past_future] group; no future targets",
            backend_input_sha256=fingerprint_json(payload_document(payload)),
            requested_revision=self.revision,
            requested_device=self.device,
            requested_weights_sha256=self.weights_sha256,
            upstream_commit=UPSTREAM_COMMIT,
            **self._binding,
            preprocessing="masked history -> NaN; official native linear interpolation",
            predict_options=dict(PREDICT_OPTIONS),
            unavailable_history_cells=unavailable,
            license_scope="timesfm-non-commercial-license-v1.0; research/non-production weights",
        )

    def forecast_request(self, request):
        self.validate_request(request)
        result = self._forecast(
            timesfm3_request_payload(request),
            horizon=request.horizon,
            quantiles=request.quantiles,
            names=request.target_columns,
            unavailable=int((~request.history_available.to_numpy()).sum()),
        )
        result.validate_request_alignment(request)
        return result

    def forecast(self, X, quantiles, pred_len):
        prepared = prepare_forecast_input(X, quantiles=quantiles, pred_len=pred_len)
        if any(q not in DECILES for q in prepared.quantiles) or len(prepared.X) > MAX_CONTEXT:
            raise ValueError("TimesFM3 legacy input exceeds context/quantile support.")
        return self._forecast(
            {
                "context": prepared.X.T.copy(),
                "past_only_covariates": None,
                "past_future_covariates": None,
            },
            horizon=prepared.pred_len,
            quantiles=prepared.quantiles,
            names=prepared.feature_names,
            unavailable=0,
        )


def verify_forecast_evidence(request, route, forecast):
    """Rebuild the lawful backend payload/binding using core dependencies only."""
    raw, metadata = route.to_dict(), forecast.metadata
    kwargs = raw["adapter_kwargs"]
    expected = {
        "model_id": route.model_id or MODEL_ID,
        "requested_revision": kwargs.get("revision", REVISION),
        "resolved_revision": kwargs.get("revision", REVISION),
        "requested_weights_sha256": kwargs.get("weights_sha256", WEIGHTS_SHA256),
        "weights_sha256": kwargs.get("weights_sha256", WEIGHTS_SHA256),
        "upstream_commit": UPSTREAM_COMMIT,
        "upstream_source_sha256": SOURCE_SHA256,
        "config_sha256": CONFIG_SHA256,
        "requested_device": kwargs.get("device", "cpu"),
        "predict_options": PREDICT_OPTIONS,
        "backend_input_sha256": fingerprint_json(
            payload_document(timesfm3_request_payload(request))
        ),
    }
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise ValueError(
            "TimesFM3 saved payload/checkpoint/source binding differs from the frozen request."
        )
    if forecast.point_kind is not PointKind.Q0_5_MEDIAN:
        raise ValueError("TimesFM3 native point kind must remain q0.5 median.")
