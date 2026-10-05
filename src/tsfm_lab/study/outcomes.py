"""Typed, verified analysis input; persisted cell JSON remains unchanged."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tsfm_lab.core.result import ForecastResult
from tsfm_lab.evaluation.contracts import EvaluationTarget
from tsfm_lab.evaluation.records import MetricRecord
from tsfm_lab.protocol.request import ForecastRequest


@dataclass(frozen=True)
class StudyOutcome:
    cell_id: str
    case_id: str
    model_key: str
    run_id: str
    job_id: str
    status: Literal["evaluated", "execution_failed", "score_failed"]
    request: ForecastRequest
    target: EvaluationTarget
    forecast: ForecastResult | None = None
    metrics: tuple[MetricRecord, ...] = ()
    elapsed_seconds: float | None = None
    cache_hit: bool | None = None
    error_type: str | None = None
    error: str | None = None

    @property
    def pair_key(self):
        return tuple(self.request.series_key), self.request.origin.target_start_index

    @classmethod
    def from_verified(cls, row, *, request, target, forecast=None, metrics=()):
        return cls(
            **{
                key: row[key]
                for key in ("cell_id", "case_id", "model_key", "run_id", "job_id", "status")
            },
            request=request,
            target=target,
            forecast=forecast,
            metrics=tuple(metrics),
            **{
                key: row.get(key) for key in ("elapsed_seconds", "cache_hit", "error_type", "error")
            },
        )
