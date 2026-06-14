import numpy as np


def plot_feature_forecast(
    X: np.ndarray,
    result,
    feature_id: int = 0,
    history_len: int = 200,
    lower: float = 0.1,
    upper: float = 0.9,
):
    """Plot one feature's history, point forecast, and optional quantile interval."""

    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ImportError(
            "Plotting requires matplotlib. Install it with:\n\n"
            "    pip install -e '.[viz]'\n"
        ) from exc

    result.validate()

    T, F = X.shape
    point = result.point
    H = point.shape[0]

    if not 0 <= feature_id < F:
        raise ValueError(f"feature_id must be in [0, {F - 1}], got {feature_id}.")

    hist_start = max(0, T - history_len)
    hist_x = np.arange(hist_start, T)
    fut_x = np.arange(T, T + H)

    plt.figure(figsize=(12, 4))
    plt.plot(hist_x, X[hist_start:T, feature_id], label="history")
    plt.plot(fut_x, point[:, feature_id], label="forecast point")

    if lower in result.quantile_levels and upper in result.quantile_levels:
        lower_idx = result.quantile_levels.index(lower)
        upper_idx = result.quantile_levels.index(upper)

        plt.fill_between(
            fut_x,
            result.quantiles[lower_idx, :, feature_id],
            result.quantiles[upper_idx, :, feature_id],
            alpha=0.2,
            label=f"{int((upper - lower) * 100)}% interval",
        )

    plt.title(f"{result.model_name} forecast for feature_{feature_id}")
    plt.xlabel("timestep")
    plt.ylabel("value")
    plt.legend()
    plt.tight_layout()
    plt.show()
