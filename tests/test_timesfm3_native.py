"""Native TimesFM3 contracts: axes, visibility and saved provenance, no ML import."""

from copy import deepcopy
from types import SimpleNamespace
import hashlib
import sys

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters import timesfm3_native as module
from tsfm_lab.adapters.capabilities import AdapterCapabilityError
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.tasks.origin import ForecastOrigin


def request(*, quantiles=(0.1, 0.5, 0.9)):
    history = pd.DataFrame(
        {name: np.arange(8) + 10 * i for i, name in enumerate(("y", "z", "p", "f"))}
    )
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(target_start_index=8),
        series_key=(),
        horizon=3,
        quantiles=quantiles,
        frequency="h",
        target_columns=("y", "z"),
        past_covariates=("p",),
        future_covariates=("f",),
        static_feature_names=(),
        history=history,
        history_available=pd.DataFrame(True, index=history.index, columns=history.columns),
        future_known=pd.DataFrame({"f": [108, 109, 110]}),
        static_features={},
    )


class FakeBackend:
    global_context = module.MAX_CONTEXT

    def predict(self, *, context, horizon, return_quantiles, **kwargs):
        self.last = dict(
            context=context, horizon=horizon, return_quantiles=return_quantiles, **kwargs
        )
        # Unique variate/step/quantile values detect accidental axis permutations.
        values = np.arange(len(context) * horizon * 9, dtype=np.float32).reshape(
            len(context), horizon, 9
        )
        return SimpleNamespace(
            forecast=values[:, :, 4], quantiles=values if return_quantiles else None
        )


@pytest.fixture
def backend(monkeypatch):
    model, calls = FakeBackend(), []

    def load(*args):
        calls.append(args)
        return model, {
            "resolved_revision": module.REVISION,
            "weights_sha256": module.WEIGHTS_SHA256,
            "config_sha256": module.CONFIG_SHA256,
            "upstream_source_sha256": module.SOURCE_SHA256,
        }

    monkeypatch.setattr(module, "_load_backend", load)
    model.calls = calls
    return model


def test_native_roles_and_hidden_values_have_lossless_distinct_axes():
    r = request()
    r.history_available.loc[7, "p"] = False
    a = deepcopy(r)
    r.history.loc[7, "p"] = np.nan
    a.history.loc[7, "p"] = 10**9
    payload = module.timesfm3_request_payload(r)
    assert payload["context"].shape == (2, 8)
    assert payload["past_only_covariates"].shape == (1, 8)
    assert payload["past_future_covariates"].shape == (1, 11)
    np.testing.assert_array_equal(
        payload["past_future_covariates"][0], [30, 31, 32, 33, 34, 35, 36, 37, 108, 109, 110]
    )
    assert module.payload_document(payload) == module.payload_document(
        module.timesfm3_request_payload(a)
    )
    assert np.isnan(payload["past_only_covariates"][0, -1])


def test_native_session_keeps_target_order_quantile_axes_and_binding(backend):
    adapter, r = module.TimesFM3NativeForecaster(), request()
    result = adapter.forecast_request(r)
    assert result.point.shape == (3, 2) and result.quantiles.shape == (3, 3, 2)
    assert result.feature_names == ["y", "z"]
    assert result.point[0, 1] == 31 and result.quantiles[2, 0, 1] == 35
    assert result.metadata["preprocessing"].startswith("masked history -> NaN")
    module.verify_forecast_evidence(r, ModelRoute.from_dict("timesfm3_native"), result)
    empty = adapter.forecast_request(request(quantiles=()))
    assert empty.quantiles.shape == (0, 3, 2)
    assert not backend.last["return_quantiles"]
    assert len(backend.calls) == 1
    adapter.unload()
    adapter.load()
    assert len(backend.calls) == 2


@pytest.mark.parametrize(
    "field",
    [
        "backend_input_sha256",
        "resolved_revision",
        "weights_sha256",
        "upstream_source_sha256",
        "predict_options",
    ],
)
def test_saved_native_evidence_rejects_forged_binding(backend, field):
    r = request()
    result = module.TimesFM3NativeForecaster().forecast_request(r)
    result.metadata[field] = "forged"
    with pytest.raises(ValueError, match="binding"):
        module.verify_forecast_evidence(r, ModelRoute.from_dict("timesfm3_native"), result)


@pytest.mark.parametrize(
    "invalid", ["visible_nan", "future_nan", "all_target_hidden", "static", "quantile", "context"]
)
def test_illegal_input_fails_before_model_load(backend, invalid):
    r = request()
    if invalid == "visible_nan":
        r.history.loc[7, "p"] = np.nan
    elif invalid == "future_nan":
        r.future_known.loc[2, "f"] = np.nan
    elif invalid == "all_target_hidden":
        r.history_available.loc[:, "y"] = False
    elif invalid == "static":
        r.static_feature_names, r.static_features = ("region",), {"region": "x"}
    elif invalid == "quantile":
        r.quantiles = (0.15,)
    else:
        r.history = pd.concat([r.history] * 2000, ignore_index=True)
        r.history_available = pd.concat([r.history_available] * 2000, ignore_index=True)
    with pytest.raises((ValueError, AdapterCapabilityError)):
        module.TimesFM3NativeForecaster().forecast_request(r)
    assert not backend.calls


@pytest.mark.parametrize(
    "invalid", ["point_axis", "quantile_axis", "median", "nonfinite", "point_only"]
)
def test_output_corruption_is_rejected(invalid):
    point, quantiles = np.zeros((2, 3)), np.zeros((2, 3, 9))
    levels = (0.1, 0.5, 0.9)
    if invalid == "point_axis":
        point = point.T
    elif invalid == "quantile_axis":
        quantiles = quantiles.transpose(2, 1, 0)
    elif invalid == "median":
        quantiles[:, :, 4] += 1
    elif invalid == "nonfinite":
        point[0, 0] = np.nan
    else:
        levels = ()
    with pytest.raises(ValueError):
        module.outputs_to_arrays(
            SimpleNamespace(forecast=point, quantiles=quantiles),
            targets=2,
            horizon=3,
            quantiles=levels,
        )


@pytest.mark.parametrize("corrupt", [None, "source", "weights", "config", "revision", "quantiles"])
def test_real_loader_rejects_drift_before_returning_model(tmp_path, monkeypatch, corrupt):
    source = tmp_path / "timesfm3"
    source.mkdir()
    (source / "__init__.py").write_bytes(b"# upstream\r\n")
    digest = module.fingerprint_json({"__init__.py": hashlib.sha256(b"# upstream\n").hexdigest()})
    snapshot = tmp_path / module.REVISION
    snapshot.mkdir()
    (snapshot / "config.json").write_bytes(b"configuration")
    (snapshot / "model.safetensors").write_bytes(b"weights")
    weight_hash = hashlib.sha256(b"weights").hexdigest()
    monkeypatch.setattr(module, "SOURCE_SHA256", digest)
    monkeypatch.setattr(module, "CONFIG_SHA256", hashlib.sha256(b"configuration").hexdigest())
    config = SimpleNamespace(quantiles=module.DECILES, median_quantile_index=4)
    model = SimpleNamespace(config=config)
    factory = SimpleNamespace(from_pretrained=lambda *a, **k: model)
    monkeypatch.setitem(
        sys.modules,
        "timesfm3",
        SimpleNamespace(__file__=str(source / "__init__.py"), TimesFM3Forecaster=factory),
    )
    selected = snapshot if corrupt != "revision" else tmp_path / "wrong-revision"
    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        SimpleNamespace(snapshot_download=lambda *a, **k: str(selected)),
    )
    if corrupt == "source":
        (source / "__init__.py").write_bytes(b"# changed")
    if corrupt == "weights":
        (snapshot / "model.safetensors").write_bytes(b"changed")
    if corrupt == "config":
        (snapshot / "config.json").write_bytes(b"changed")
    if corrupt == "quantiles":
        config.median_quantile_index = 0
    if corrupt:
        with pytest.raises(ValueError):
            module._load_backend(module.MODEL_ID, module.REVISION, weight_hash, "cpu")
    else:
        loaded, binding = module._load_backend(module.MODEL_ID, module.REVISION, weight_hash, "cpu")
        assert loaded is model and binding["weights_sha256"] == weight_hash
