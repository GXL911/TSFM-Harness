from tsfm_lab import forecast_zero_shot, make_fake_X


def main():
    X = make_fake_X(T=512, F=6, seed=42)

    result = forecast_zero_shot(
        X=X,
        pred_len=48,
        quantiles=[0.1, 0.5, 0.9],
        model_name="chronos2",
        freq="h",
        temp_dir=".tsfm_lab_tmp",
    )

    print("model:", result.model_name)
    print("point shape:", result.point.shape)
    print("quantiles shape:", result.quantiles.shape)
    print("quantile levels:", result.quantile_levels)
    print("metadata:", result.metadata)

    assert result.point.shape == (48, 6)
    assert result.quantiles.shape == (3, 48, 6)

    print("Chronos-2 quickstart passed.")


if __name__ == "__main__":
    main()
