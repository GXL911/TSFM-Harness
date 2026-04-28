import numpy as np
import torch
from transformers import TimesFm2_5ModelForPrediction


MODEL_ID = "google/timesfm-2.5-200m-transformers"


def main() -> None:
    model, loading_info = TimesFm2_5ModelForPrediction.from_pretrained(
        MODEL_ID,
        output_loading_info=True,
    )

    missing = loading_info.get("missing_keys", [])
    unexpected = loading_info.get("unexpected_keys", [])
    mismatched = loading_info.get("mismatched_keys", [])

    print("model class:", model.__class__.__name__)
    print("model_type:", model.config.model_type)
    print("missing_keys:", len(missing))
    print("unexpected_keys:", len(unexpected))
    print("mismatched_keys:", len(mismatched))

    if model.__class__.__name__ != "TimesFm2_5ModelForPrediction":
        raise RuntimeError(f"Wrong model class: {model.__class__.__name__}")

    if model.config.model_type != "timesfm2_5":
        raise RuntimeError(f"Wrong model_type: {model.config.model_type}")

    if missing or mismatched:
        raise RuntimeError(
            "Checkpoint did not load cleanly. "
            f"missing={len(missing)}, mismatched={len(mismatched)}"
        )

    model = model.to(torch.float32).eval()

    X = np.stack(
        [
            np.linspace(0, 1, 100, dtype=np.float32),
            np.sin(np.linspace(0, 20, 100, dtype=np.float32)),
        ],
        axis=1,
    )  # [T, F] = [100, 2]

    device = next(model.parameters()).device

    past_values = [
        torch.tensor(X[:, j], dtype=torch.float32, device=device) for j in range(X.shape[1])
    ]

    with torch.no_grad():
        outputs = model(
            past_values=past_values,
            return_dict=True,
        )

    print("model.config.quantiles:", model.config.quantiles)
    print("model.config.horizon_length:", model.config.horizon_length)
    print("model.config.context_length:", model.config.context_length)
    print("mean_predictions:", outputs.mean_predictions.shape)
    print("full_predictions:", outputs.full_predictions.shape)


if __name__ == "__main__":
    main()
