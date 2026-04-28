from tsfm_lab import forecast_zero_shot, make_fake_X
from tsfm_lab.evaluation.metrics import evaluate_forecast


def main():
    H = 48

    X_full = make_fake_X(T=600, F=6, seed=42)

    X_context = X_full[:-H]
    y_true = X_full[-H:]

    result = forecast_zero_shot(
        X=X_context,
        pred_len=H,
        quantiles=[0.1, 0.5, 0.9],
        model_name="chronos2",
        temp_dir=".tsfm_lab_tmp",
    )

    scores = evaluate_forecast(y_true, result)

    print("scores:")
    for key, value in scores.items():
        print(f"  {key}: {value:.6f}")


if __name__ == "__main__":
    main()
