import numpy as np
import torch
from transformers import TimesFm2_5ModelForPrediction


def main() -> None:
    model_id = "google/timesfm-2.5-200m-transformers"

    model = TimesFm2_5ModelForPrediction.from_pretrained(
        model_id,
        device_map="auto",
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
