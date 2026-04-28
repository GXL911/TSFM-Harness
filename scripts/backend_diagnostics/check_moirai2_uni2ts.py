import numpy as np
import pandas as pd
from gluonts.dataset.pandas import PandasDataset
from uni2ts.model.moirai2 import Moirai2Forecast, Moirai2Module


MODEL_ID = "Salesforce/moirai-2.0-R-small"


def main() -> None:
    T = 240
    F = 2
    H = 24

    t = np.arange(T)
    X = np.stack(
        [
            10.0 + np.sin(2 * np.pi * t / 24),
            5.0 + np.cos(2 * np.pi * t / 24),
        ],
        axis=1,
    ).astype(np.float32)

    df = pd.DataFrame(
        X,
        index=pd.date_range("2000-01-01", periods=T, freq="h"),
        columns=[f"feature_{j}" for j in range(F)],
    )

    ds = PandasDataset(dict(df))

    model = Moirai2Forecast(
        module=Moirai2Module.from_pretrained(MODEL_ID),
        prediction_length=H,
        context_length=min(1680, T),
        target_dim=1,
        feat_dynamic_real_dim=0,
        past_feat_dynamic_real_dim=0,
    )

    predictor = model.create_predictor(batch_size=8)
    forecasts = list(predictor.predict(ds))

    print("model_id:", MODEL_ID)
    print("T:", T)
    print("F:", F)
    print("H:", H)
    print("num forecasts:", len(forecasts))

    for i, forecast in enumerate(forecasts[:2]):
        print("forecast", i)
        print("type:", type(forecast))
        print("has mean:", hasattr(forecast, "mean"))
        print("has quantile:", hasattr(forecast, "quantile"))
        print("has samples:", hasattr(forecast, "samples"))

        if hasattr(forecast, "mean"):
            print("mean shape:", np.asarray(forecast.mean).shape)

        for q in [0.1, 0.5, 0.9]:
            try:
                qv = forecast.quantile(q)
                print(f"q={q} shape:", np.asarray(qv).shape)
            except Exception as exc:
                print(f"q={q} failed:", repr(exc))

        if hasattr(forecast, "samples"):
            print("samples shape:", np.asarray(forecast.samples).shape)


if __name__ == "__main__":
    main()
