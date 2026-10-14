"""Canonical datasets and synthetic data helpers."""

from tsfm_lab.data.dataset import ForecastDataset, SeriesKey
from tsfm_lab.data.fake import make_fake_X

__all__ = ["ForecastDataset", "SeriesKey", "make_fake_X"]
