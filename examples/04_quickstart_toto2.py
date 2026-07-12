from tsfm_lab import forecast_zero_shot
from tsfm_lab.core.semantics import CrossFeatureSemantics, InputLayout
from tsfm_lab.data.fake import make_fake_X


def main() -> None:
    X = make_fake_X(T=512, F=6, seed=42)

    result = forecast_zero_shot(
        X=X,
        pred_len=48,
        quantiles=[0.1, 0.5, 0.9],
        model_name="toto2",
    )

    print("model:", result.model_name)
    print("point shape:", result.point.shape)
    print("quantiles shape:", result.quantiles.shape)
    print("quantile levels:", result.quantile_levels)
    print("metadata:", result.metadata)

    assert result.point.shape == (48, 6)
    assert result.quantiles.shape == (3, 48, 6)
    assert result.semantics.input_layout is InputLayout.JOINT_MATRIX
    assert result.semantics.cross_feature_semantics is CrossFeatureSemantics.LEARNED_JOINT

    print("Toto2 quickstart passed.")


if __name__ == "__main__":
    main()
