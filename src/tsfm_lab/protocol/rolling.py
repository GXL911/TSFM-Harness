from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


@dataclass(frozen=True)
class RollingOriginProtocol:
    """Deterministically enumerate forecast origins for one series.

    If ``first_target_start_index`` is omitted and ``num_origins`` is set, the
    protocol anchors the requested number of origins at the latest feasible
    origin. This matches the common "evaluate the last N windows" benchmark
    pattern while keeping the resulting origin indices explicit.
    """

    stride: int = 1
    first_target_start_index: int | None = None
    num_origins: int | None = None

    def __post_init__(self) -> None:
        if type(self.stride) is not int or self.stride < 1:
            raise ValueError("stride must be a positive integer.")
        if self.first_target_start_index is not None and (
            type(self.first_target_start_index) is not int
            or self.first_target_start_index < 1
        ):
            raise ValueError("first_target_start_index must be None or an integer >= 1.")
        if self.num_origins is not None and (
            type(self.num_origins) is not int or self.num_origins < 1
        ):
            raise ValueError("num_origins must be None or a positive integer.")

    @classmethod
    def single_holdout(cls) -> RollingOriginProtocol:
        """Return a protocol that evaluates only the latest feasible origin."""

        return cls(num_origins=1)

    def identity_payload(self) -> dict[str, Any]:
        """Return generic protocol identity without benchmark-layer ownership."""

        return {
            "kind": "rolling_origin",
            "stride": self.stride,
            "first_target_start_index": self.first_target_start_index,
            "num_origins": self.num_origins,
        }

    def enumerate_origins(
        self,
        task: ForecastTaskSpec,
        *,
        total_length: int,
    ) -> tuple[ForecastOrigin, ...]:
        """Enumerate validated origins in ascending chronological order."""

        if not isinstance(task, ForecastTaskSpec):
            raise TypeError("task must be a ForecastTaskSpec.")
        if type(total_length) is not int or total_length < 1:
            raise ValueError("total_length must be a positive integer.")

        min_origin = task.context_length if task.context_length is not None else 1
        max_origin = total_length - task.horizon
        if max_origin < min_origin:
            raise ValueError(
                "series is too short for task: "
                f"total_length={total_length}, horizon={task.horizon}, "
                f"context_length={task.context_length}."
            )

        if self.first_target_start_index is not None:
            start = self.first_target_start_index
        elif self.num_origins is not None:
            start = max_origin - self.stride * (self.num_origins - 1)
        else:
            start = min_origin

        if start < min_origin:
            raise ValueError(
                "protocol requests an origin before minimum history is available: "
                f"start={start}, minimum={min_origin}."
            )
        if start > max_origin:
            raise ValueError(
                "protocol first origin exceeds latest feasible origin: "
                f"start={start}, latest={max_origin}."
            )

        if self.num_origins is None:
            indices = tuple(range(start, max_origin + 1, self.stride))
        else:
            indices = tuple(start + i * self.stride for i in range(self.num_origins))
            if indices[-1] > max_origin:
                raise ValueError(
                    "protocol requests more origins than fit in the series: "
                    f"last={indices[-1]}, latest={max_origin}."
                )

        origins = tuple(
            ForecastOrigin(
                target_start_index=index,
                origin_id=f"origin-{index}",
            )
            for index in indices
        )
        for origin in origins:
            task.validate_origin(origin, total_length=total_length)
        return origins
