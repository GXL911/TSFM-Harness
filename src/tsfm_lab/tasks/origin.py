from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ForecastOrigin:
    """One forecast cut expressed without off-by-one ambiguity.

    ``target_start_index`` is the zero-based index of the first row to predict.
    All model-visible target history must therefore lie strictly before this
    index, and the evaluation target occupies
    ``[target_start_index, target_start_index + horizon)``.
    """

    target_start_index: int
    timestamp: str | None = None
    origin_id: str | None = None

    def __post_init__(self) -> None:
        if type(self.target_start_index) is not int or self.target_start_index < 1:
            raise ValueError("target_start_index must be an integer >= 1.")

        for field_name in ("timestamp", "origin_id"):
            value = getattr(self, field_name)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{field_name} must be None or a non-empty string.")
                object.__setattr__(self, field_name, value.strip())

    def validate_window(
        self,
        *,
        total_length: int,
        horizon: int,
        context_length: int | None,
    ) -> None:
        """Validate that this origin fits the available sequence and task window."""

        if type(total_length) is not int or total_length < 1:
            raise ValueError("total_length must be a positive integer.")
        if type(horizon) is not int or horizon < 1:
            raise ValueError("horizon must be a positive integer.")
        if context_length is not None and (
            type(context_length) is not int or context_length < 1
        ):
            raise ValueError("context_length must be None or a positive integer.")

        if self.target_start_index + horizon > total_length:
            raise ValueError(
                "forecast target exceeds available data: "
                f"target_start_index={self.target_start_index}, "
                f"horizon={horizon}, total_length={total_length}."
            )

        if context_length is not None and self.target_start_index < context_length:
            raise ValueError(
                "not enough history for requested context_length: "
                f"target_start_index={self.target_start_index}, "
                f"context_length={context_length}."
            )

    def context_bounds(self, context_length: int | None) -> tuple[int, int]:
        """Return the half-open context interval ``[start, target_start_index)``."""

        if context_length is None:
            return 0, self.target_start_index
        if type(context_length) is not int or context_length < 1:
            raise ValueError("context_length must be None or a positive integer.")
        return max(0, self.target_start_index - context_length), self.target_start_index

    def target_bounds(self, horizon: int) -> tuple[int, int]:
        """Return the half-open evaluation interval for ``horizon``."""

        if type(horizon) is not int or horizon < 1:
            raise ValueError("horizon must be a positive integer.")
        return self.target_start_index, self.target_start_index + horizon
