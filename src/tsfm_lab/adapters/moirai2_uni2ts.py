"""Moirai2 Uni2TS/GluonTS adapter.

Input mode:
    X[T,F] -> F independent GluonTS univariate series.

Output:
    GluonTS QuantileForecast objects
    -> ForecastResult(point[H,F], quantiles[Q,H,F]).

Important:
    Moirai2 treats multivariate data as independent univariate tasks; this
    adapter is not native multivariate.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tsfm_lab.adapters._common import (
    build_adapter_result,
    prepare_forecast_input,
    require_frequency,
)
from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)


def _as_1d_forecast(values, *, pred_len: int, label: str) -> np.ndarray:
    arr = np.asarray(values, dtype=np.float32)

    if arr.ndim == 2 and 1 in arr.shape:
        arr = arr.reshape(-1)

    if arr.ndim != 1:
        raise ValueError(f"{label} must be a 1D forecast with shape [H], got {arr.shape}.")

    if arr.shape[0] < pred_len:
        raise ValueError(
            f"{label} returned length {arr.shape[0]}, expected at least pred_len={pred_len}."
        )

    return arr[:pred_len]


def _quantile_from_samples(forecast, q: float, *, pred_len: int, feature_name: str) -> np.ndarray:
    if not hasattr(forecast, "samples"):
        raise ValueError(
            f"Forecast for {feature_name!r} does not expose quantile(q) or samples."
        )

    samples = np.asarray(forecast.samples, dtype=np.float32)

    if samples.ndim == 3 and samples.shape[-1] == 1:
        samples = samples[:, :, 0]

    if samples.ndim != 2:
        raise ValueError(
            f"Forecast samples for {feature_name!r} must have shape [S, H], got {samples.shape}."
        )

    if samples.shape[1] < pred_len:
        raise ValueError(
            f"Forecast samples for {feature_name!r} returned length {samples.shape[1]}, "
            f"expected at least pred_len={pred_len}."
        )

    return np.quantile(samples[:, :pred_len], q, axis=0).astype(np.float32)


def _extract_quantile(forecast, q: float, *, pred_len: int, feature_name: str) -> np.ndarray:
    quantile_fn = getattr(forecast, "quantile", None)

    if callable(quantile_fn):
        try:
            return _as_1d_forecast(
                quantile_fn(q),
                pred_len=pred_len,
                label=f"quantile({q}) for {feature_name!r}",
            )
        except ValueError:
            raise
        except Exception as exc:
            if not hasattr(forecast, "samples"):
                raise ValueError(
                    f"Forecast for {feature_name!r} failed to provide quantile {q}."
                ) from exc

    return _quantile_from_samples(forecast, q, pred_len=pred_len, feature_name=feature_name)


def _extract_mean(forecast, *, pred_len: int, feature_name: str) -> np.ndarray:
    quantile_fn = getattr(forecast, "quantile", None)

    if callable(quantile_fn):
        try:
            return _as_1d_forecast(
                quantile_fn(0.5),
                pred_len=pred_len,
                label=f"median for {feature_name!r}",
            )
        except ValueError:
            raise
        except Exception:
            pass

    try:
        mean_values = forecast.mean
    except AttributeError:
        mean_values = None

    if mean_values is not None:
        return _as_1d_forecast(
            mean_values,
            pred_len=pred_len,
            label=f"mean for {feature_name!r}",
        )

    return _quantile_from_samples(forecast, 0.5, pred_len=pred_len, feature_name=feature_name)


def _forecast_objects_to_result(
    *,
    forecasts,
    quantiles: list[float],
    pred_len: int,
    feature_names: list[str],
    model_name: str,
    model_id: str,
    context_length: int,
    freq: str,
) -> ForecastResult:
    forecasts = list(forecasts)
    feature_count = len(feature_names)

    if len(forecasts) != feature_count:
        raise ValueError(
            f"Expected one forecast per feature, got {len(forecasts)} forecasts for "
            f"F={feature_count}."
        )

    mean = np.zeros((pred_len, feature_count), dtype=np.float32)
    q_arr = np.zeros((len(quantiles), pred_len, feature_count), dtype=np.float32)

    forecast_types: list[str] = []

    for j, (feature_name, forecast) in enumerate(zip(feature_names, forecasts, strict=True)):
        forecast_types.append(type(forecast).__name__)
        mean[:, j] = _extract_mean(forecast, pred_len=pred_len, feature_name=feature_name)

        for qi, q in enumerate(quantiles):
            q_arr[qi, :, j] = _extract_quantile(
                forecast,
                q,
                pred_len=pred_len,
                feature_name=feature_name,
            )

    return build_adapter_result(
        point=mean,
        quantiles=q_arr,
        quantile_levels=quantiles,
        model_name=model_name,
        feature_names=feature_names,
        point_kind=PointKind.Q0_5_MEDIAN,
        semantics=ForecastSemantics(
            input_layout=InputLayout.FEATURE_AS_ITEM,
            cross_feature_semantics=CrossFeatureSemantics.SHARED_MODEL_INDEPENDENT,
            uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
            uses_future_covariates=False,
        ),
        backend="uni2ts_gluonts",
        model_id=model_id,
        input_contract="X[T,F] -> F univariate GluonTS series",
        model_family="moirai2",
        current_adapter_variant="uni2ts_gluonts_univariate_panel",
        pred_len=pred_len,
        context_length=context_length,
        freq=freq,
        requested_quantiles=quantiles,
        forecast_object_types=sorted(set(forecast_types)),
        point_forecast_note="Moirai2 QuantileForecast does not store a separate mean.",
    )


class Moirai2Uni2TSForecaster(BaseZeroShotForecaster):
    """
    Moirai2 zero-shot adapter via Uni2TS and GluonTS.

    Public contract
    ---------------
    Input:
        X: [T, F]

    Internal representation:
        Each feature column becomes one univariate GluonTS series.

    Output:
        ForecastResult
            point: [H, F]
            quantiles: [Q, H, F]
    """

    model_name = "moirai2"

    def __init__(
        self,
        model_id: str = "Salesforce/moirai-2.0-R-small",
        context_length: int = 1680,
        batch_size: int = 32,
        freq: str | None = None,
    ) -> None:
        self.model_id = model_id
        self.context_length = context_length
        self.batch_size = batch_size
        self.freq = freq
        self._PandasDataset = None
        self._Moirai2Forecast = None
        self._module = None

    def load(self):
        """Load and cache Uni2TS classes plus the Moirai2 module."""

        if self._module is None:
            PandasDataset, Moirai2Forecast, Moirai2Module = self._import_dependencies()
            self._PandasDataset = PandasDataset
            self._Moirai2Forecast = Moirai2Forecast
            self._module = Moirai2Module.from_pretrained(self.model_id)
        return self

    def unload(self) -> None:
        """Release cached Uni2TS classes and module references."""

        self._PandasDataset = None
        self._Moirai2Forecast = None
        self._module = None

    def forecast(
        self,
        X,
        quantiles: list[float],
        pred_len: int,
    ) -> ForecastResult:
        """Forecast each feature as an independent GluonTS univariate series."""

        prepared = prepare_forecast_input(X, quantiles=quantiles, pred_len=pred_len)
        frequency = require_frequency(self.freq, model_name=self.model_name)

        self.load()
        PandasDataset = self._PandasDataset
        Moirai2Forecast = self._Moirai2Forecast

        timestamps = pd.date_range("2000-01-01", periods=prepared.X.shape[0], freq=frequency)
        df = pd.DataFrame(prepared.X, index=timestamps, columns=prepared.feature_names)
        ds = PandasDataset(dict(df))

        effective_context_length = min(int(self.context_length), prepared.X.shape[0])

        model = Moirai2Forecast(
            module=self._module,
            prediction_length=prepared.pred_len,
            context_length=effective_context_length,
            target_dim=1,
            feat_dynamic_real_dim=0,
            past_feat_dynamic_real_dim=0,
        )

        predictor = model.create_predictor(batch_size=self.batch_size)
        forecasts = list(predictor.predict(ds))

        return _forecast_objects_to_result(
            forecasts=forecasts,
            quantiles=prepared.quantiles,
            pred_len=prepared.pred_len,
            feature_names=prepared.feature_names,
            model_name=self.model_name,
            model_id=self.model_id,
            context_length=effective_context_length,
            freq=frequency,
        )

    @staticmethod
    def _import_dependencies():
        try:
            from gluonts.dataset.pandas import PandasDataset
            from uni2ts.model.moirai2 import Moirai2Forecast, Moirai2Module
        except ImportError as exc:
            raise ImportError(
                "Moirai2 adapter requires Uni2TS and GluonTS.\n"
                "Install optional dependencies with:\n\n"
                "    pip install -e '.[moirai2]'\n"
            ) from exc

        return PandasDataset, Moirai2Forecast, Moirai2Module
