from __future__ import annotations

from dataclasses import dataclass

from tsfm_lab.tasks.availability import (
    FeatureAvailabilityKind,
    FeatureAvailabilityRule,
    InformationAvailabilityContract,
)


def _normalize_names(field_name: str, values: tuple[str, ...]) -> tuple[str, ...]:
    normalized: list[str] = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field_name} entries must be non-empty strings.")
        normalized.append(value.strip())
    result = tuple(normalized)
    if len(set(result)) != len(result):
        raise ValueError(f"{field_name} must not contain duplicates: {result!r}")
    return result


@dataclass(frozen=True)
class DatasetSpec:
    """Dataset identity and schema independent of any concrete model backend.

    ``data_revision`` identifies the concrete dataset snapshot (for example a
    file hash, immutable dataset revision, or versioned release tag). It is part
    of the enclosing task fingerprint so data changes cannot silently reuse the
    same experiment identity.
    """

    dataset_id: str
    target_columns: tuple[str, ...]
    past_covariates: tuple[str, ...] = ()
    future_covariates: tuple[str, ...] = ()
    static_features: tuple[str, ...] = ()
    frequency: str | None = None
    timezone: str | None = None
    time_column: str | None = None
    series_id_columns: tuple[str, ...] = ()
    data_revision: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.dataset_id, str) or not self.dataset_id.strip():
            raise ValueError("dataset_id must be a non-empty string.")
        object.__setattr__(self, "dataset_id", self.dataset_id.strip())

        object.__setattr__(
            self,
            "target_columns",
            _normalize_names("target_columns", tuple(self.target_columns)),
        )
        object.__setattr__(
            self,
            "past_covariates",
            _normalize_names("past_covariates", tuple(self.past_covariates)),
        )
        object.__setattr__(
            self,
            "future_covariates",
            _normalize_names("future_covariates", tuple(self.future_covariates)),
        )
        object.__setattr__(
            self,
            "static_features",
            _normalize_names("static_features", tuple(self.static_features)),
        )
        object.__setattr__(
            self,
            "series_id_columns",
            _normalize_names("series_id_columns", tuple(self.series_id_columns)),
        )

        if not self.target_columns:
            raise ValueError("target_columns must contain at least one target.")

        role_groups = {
            "target_columns": self.target_columns,
            "past_covariates": self.past_covariates,
            "future_covariates": self.future_covariates,
            "static_features": self.static_features,
        }
        owner: dict[str, str] = {}
        for group_name, columns in role_groups.items():
            for column in columns:
                if column in owner:
                    raise ValueError(
                        f"feature {column!r} appears in both {owner[column]} and {group_name}."
                    )
                owner[column] = group_name

        for field_name in ("frequency", "timezone", "time_column", "data_revision"):
            value = getattr(self, field_name)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{field_name} must be None or a non-empty string.")
                object.__setattr__(self, field_name, value.strip())

        metadata_owner = set(self.series_id_columns)
        if self.time_column is not None:
            if self.time_column in metadata_owner:
                raise ValueError("time_column must not also be a series_id_column.")
            metadata_owner.add(self.time_column)

        overlap = sorted(metadata_owner.intersection(owner))
        if overlap:
            raise ValueError(
                "time/series identity columns must be separate from model features: "
                f"{overlap}."
            )

    @property
    def feature_columns(self) -> tuple[str, ...]:
        """Return all time-varying target and covariate columns in stable order."""

        return self.target_columns + self.past_covariates + self.future_covariates

    def default_availability_contract(self) -> InformationAvailabilityContract:
        """Build the least-surprising availability rules from declared feature roles."""

        rules = [
            FeatureAvailabilityRule(
                feature=feature,
                kind=FeatureAvailabilityKind.TARGET,
                max_future_steps=0,
            )
            for feature in self.target_columns
        ]
        rules.extend(
            FeatureAvailabilityRule(
                feature=feature,
                kind=FeatureAvailabilityKind.OBSERVED,
                max_future_steps=0,
            )
            for feature in self.past_covariates
        )
        rules.extend(
            FeatureAvailabilityRule(
                feature=feature,
                kind=FeatureAvailabilityKind.KNOWN_FUTURE,
                max_future_steps=None,
            )
            for feature in self.future_covariates
        )
        rules.extend(
            FeatureAvailabilityRule(
                feature=feature,
                kind=FeatureAvailabilityKind.STATIC,
                max_future_steps=None,
            )
            for feature in self.static_features
        )
        return InformationAvailabilityContract(tuple(rules))
