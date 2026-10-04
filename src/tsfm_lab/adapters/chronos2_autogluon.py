"""Chronos-2 AutoGluon adapter.

Input mode:
    X[T,F] -> F AutoGluon item_id univariate series.

Output:
    AutoGluon prediction dataframe
    -> ForecastResult(point[H,F], quantiles[Q,H,F]).

Important:
    This adapter does not expose Chronos2Pipeline direct multivariate or
    covariate-informed paths.
"""

import shutil
import uuid
from pathlib import Path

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


DEFAULT_CHRONOS2_AUTOGLUON_MODEL_ID = "autogluon/chronos-2"


class Chronos2AutoGluonForecaster(BaseZeroShotForecaster):
    """
    Chronos-2 zero-shot adapter via AutoGluon.

    Public contract
    ---------------
    Input:
        X: [T, F]

    Internal representation:
        Each feature column becomes one AutoGluon item_id.

    Output:
        ForecastResult
            point: [H, F]
            quantiles: [Q, H, F]
    """

    model_name = "chronos2"

    def __init__(
        self,
        model_id: str = DEFAULT_CHRONOS2_AUTOGLUON_MODEL_ID,
        freq: str | None = None,
        preset: str = "chronos2",
        eval_metric: str = "WQL",
        verbosity: int = 0,
        log_to_file: bool = False,
        path: str | Path | None = None,
        temp_dir: str | Path | None = None,
    ) -> None:
        self.model_id = model_id
        self.freq = freq
        self.preset = preset
        self.eval_metric = eval_metric
        self.verbosity = verbosity
        self.log_to_file = log_to_file
        self.path = None if path is None else Path(path)
        self.temp_dir = None if temp_dir is None else Path(temp_dir)

    def forecast(
        self,
        X: np.ndarray,
        quantiles: list[float],
        pred_len: int,
    ) -> ForecastResult:
        """Fit the AutoGluon Chronos-2 preset on the context panel and predict."""

        prepared = prepare_forecast_input(X, quantiles=quantiles, pred_len=pred_len)
        frequency = require_frequency(self.freq, model_name=self.model_name)

        ts_data = self._to_autogluon_panel(
            X=prepared.X,
            feature_names=prepared.feature_names,
            freq=frequency,
        )

        TimeSeriesPredictor = self._import_autogluon_predictor()

        if self.path is not None:
            forecast_df = self._fit_predict(
                TimeSeriesPredictor=TimeSeriesPredictor,
                ts_data=ts_data,
                pred_len=prepared.pred_len,
                quantiles=prepared.quantiles,
                path=self.path,
                freq=frequency,
            )
        else:
            temp_parent = self.temp_dir or Path.cwd()
            temp_parent.mkdir(parents=True, exist_ok=True)
            predictor_path = temp_parent / f"tsfm_lab_{uuid.uuid4().hex}"

            try:
                forecast_df = self._fit_predict(
                    TimeSeriesPredictor=TimeSeriesPredictor,
                    ts_data=ts_data,
                    pred_len=prepared.pred_len,
                    quantiles=prepared.quantiles,
                    path=predictor_path,
                    freq=frequency,
                )
            finally:
                shutil.rmtree(predictor_path, ignore_errors=True)

        result = self._from_autogluon_forecast(
            forecast_df=forecast_df,
            feature_names=prepared.feature_names,
            quantiles=prepared.quantiles,
            pred_len=prepared.pred_len,
            freq=frequency,
        )

        return result

    def _fit_predict(
        self,
        TimeSeriesPredictor,
        ts_data,
        pred_len: int,
        quantiles: list[float],
        path: Path,
        freq: str,
    ):
        predictor_path = str(path)

        predictor = TimeSeriesPredictor(
            prediction_length=pred_len,
            target="target",
            quantile_levels=quantiles,
            eval_metric=self.eval_metric,
            freq=freq,
            path=predictor_path,
            verbosity=self.verbosity,
            log_to_file=self.log_to_file,
        )

        predictor = predictor.fit(
            ts_data,
            presets=self.preset,
            hyperparameters={"Chronos2": {"model_path": self.model_id, "fine_tune": False}},
            enable_ensemble=False,
        )

        return predictor.predict(ts_data)

    @staticmethod
    def _import_autogluon_predictor():
        try:
            from autogluon.timeseries import TimeSeriesPredictor
        except ImportError as exc:
            raise ImportError(
                "Chronos-2 AutoGluon adapter requires AutoGluon TimeSeries.\n"
                "Install it with:\n\n"
                "    pip install -e '.[chronos2]'\n"
            ) from exc

        return TimeSeriesPredictor

    @staticmethod
    def _import_autogluon_dataframe():
        try:
            from autogluon.timeseries import TimeSeriesDataFrame
        except ImportError as exc:
            raise ImportError(
                "Chronos-2 AutoGluon adapter requires AutoGluon TimeSeries.\n"
                "Install it with:\n\n"
                "    pip install -e '.[chronos2]'\n"
            ) from exc

        return TimeSeriesDataFrame

    @staticmethod
    def _take_forecast_values(item_forecast, column, pred_len: int, item_name: str):
        values = item_forecast[column].to_numpy(dtype=np.float32)

        if len(values) < pred_len:
            raise ValueError(
                f"Forecast for item {item_name!r} column {column!r} has length {len(values)}, "
                f"expected at least pred_len={pred_len}."
            )

        return values[:pred_len]

    def _to_autogluon_panel(
        self,
        X: np.ndarray,
        feature_names: list[str],
        freq: str,
    ):
        TimeSeriesDataFrame = self._import_autogluon_dataframe()

        T, _ = X.shape

        timestamps = pd.date_range(
            start="2000-01-01",
            periods=T,
            freq=freq,
        )

        parts = []
        for j, name in enumerate(feature_names):
            parts.append(
                pd.DataFrame(
                    {
                        "item_id": name,
                        "timestamp": timestamps,
                        "target": X[:, j],
                    }
                )
            )

        long_df = pd.concat(parts, axis=0, ignore_index=True)

        return TimeSeriesDataFrame.from_data_frame(
            long_df,
            id_column="item_id",
            timestamp_column="timestamp",
        )

    @staticmethod
    def _resolve_column(df: pd.DataFrame, col):
        candidates = [col, str(col)]

        if isinstance(col, (int, float)):
            candidates.append(str(float(col)))

        for candidate in candidates:
            if candidate in df.columns:
                return candidate

        raise KeyError(
            f"Column {col!r} not found in forecast output. "
            f"Available columns: {list(df.columns)}"
        )

    def _from_autogluon_forecast(
        self,
        forecast_df,
        feature_names: list[str],
        quantiles: list[float],
        pred_len: int,
        freq: str | None = None,
    ) -> ForecastResult:
        F = len(feature_names)
        Q = len(quantiles)

        mean = np.zeros((pred_len, F), dtype=np.float32)
        q_arr = np.zeros((Q, pred_len, F), dtype=np.float32)

        for j, name in enumerate(feature_names):
            item_forecast = forecast_df.loc[name]

            mean_col = self._resolve_column(item_forecast, "mean")
            mean[:, j] = self._take_forecast_values(
                item_forecast=item_forecast,
                column=mean_col,
                pred_len=pred_len,
                item_name=name,
            )

            for qi, q in enumerate(quantiles):
                q_col = self._resolve_column(item_forecast, q)
                q_arr[qi, :, j] = self._take_forecast_values(
                    item_forecast=item_forecast,
                    column=q_col,
                    pred_len=pred_len,
                    item_name=name,
                )

        return build_adapter_result(
            point=mean,
            quantiles=q_arr,
            quantile_levels=quantiles,
            model_name=self.model_name,
            feature_names=feature_names,
            point_kind=PointKind.BACKEND_MEAN,
            semantics=ForecastSemantics(
                input_layout=InputLayout.FEATURE_AS_ITEM,
                cross_feature_semantics=CrossFeatureSemantics.SHARED_MODEL_INDEPENDENT,
                uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
                uses_future_covariates=False,
            ),
            backend="autogluon",
            model_id=self.model_id,
            input_contract="X[T,F] -> F item_id series",
            model_family="chronos2",
            current_adapter_variant="autogluon_panel",
            preset=self.preset,
            freq=freq,
            pred_len=pred_len,
            requested_quantiles=quantiles,
        )
