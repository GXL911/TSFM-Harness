"""The explicitly verified FEV/datasets loading profile, not a scorer override."""

from importlib import metadata
from unittest.mock import patch

VERIFIED_PROFILE = {"fev": "0.10.0", "datasets": "4.4.1"}


def check_fev_compatibility():
    actual = {name: metadata.version(name) for name in VERIFIED_PROFILE}
    if actual != VERIFIED_PROFILE:
        raise ValueError(
            f"unverified FEV loading profile: {actual}; verified profile is {VERIFIED_PROFILE}."
        )
    return actual


def load_fev_task(task):
    """Run upstream preprocessing serially in the verified software profile."""
    check_fev_compatibility()
    from datasets import Dataset

    original_map = Dataset.map

    def serial_map(dataset, *args, **kwargs):
        kwargs["num_proc"] = None
        return original_map(dataset, *args, **kwargs)

    with patch.object(Dataset, "map", serial_map):
        task.load_full_dataset(num_proc=1)
