import numpy as np


def make_fake_X(T: int = 512, F: int = 6, seed: int = 42) -> np.ndarray:
    """Generate deterministic synthetic ``X[T, F]`` data for adapter smoke tests.

    The fake series contains trend, daily/weekly seasonality, lagged feature
    correlations, and noise. It is a reference-control matrix for exercising
    adapters and metric plumbing, not a real-data benchmark distribution.
    """
    if T <= 0:
        raise ValueError(f"T must be positive, got {T}.")

    if F <= 0:
        raise ValueError(f"F must be positive, got {F}.")

    rng = np.random.default_rng(seed)
    t = np.arange(T)

    X = np.zeros((T, F), dtype=np.float32)

    base = (
        10.0
        + 0.01 * t
        + 2.0 * np.sin(2 * np.pi * t / 24)
        + 0.8 * np.sin(2 * np.pi * t / 168)
        + rng.normal(0.0, 0.3, size=T)
    )

    X[:, 0] = base

    # Remaining features are noisy, phase-shifted, lagged views of feature 0.
    # This adds weak cross-feature structure without claiming a real domain.
    for j in range(1, F):
        phase = rng.uniform(0, 2 * np.pi)
        lag = min(2 * j, 12)

        lagged = np.roll(base, lag)
        lagged[:lag] = base[0]

        X[:, j] = (
            0.4 * lagged
            + np.sin(2 * np.pi * t / 24 + phase)
            + rng.normal(0.0, 0.5, size=T)
        )

    return X.astype(np.float32)
