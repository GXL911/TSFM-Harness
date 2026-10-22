from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from tsfm_lab._internal.canonical import fingerprint_json, validate_sha256_hex
from tsfm_lab.domains.electricity.freeze import ElectricityDatasetFreezeManifest
from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    ElectricityMarketScope,
    day_ahead_decision_for_delivery_day,
    market_calendar,
)

_SCHEMA_VERSION = 1
_CONTEXT_BY_PARTITION = {"h60": 336, "m15": 1344}
_METRICS = ("mae", "rmse")


@dataclass(frozen=True)
class ElectricityBenchmarkBaseline:
    baseline_id: str
    model_name: str
    seasonality: str | None = None

    def __post_init__(self) -> None:
        for label in ("baseline_id", "model_name"):
            value = getattr(self, label)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, value.strip())
        if self.seasonality not in {None, "daily", "weekly"}:
            raise ValueError("seasonality must be None, daily, or weekly.")

    def to_dict(self) -> dict[str, object]:
        return {
            "baseline_id": self.baseline_id,
            "model_name": self.model_name,
            "seasonality": self.seasonality,
        }


@dataclass(frozen=True)
class ElectricityBenchmarkOrigin:
    origin_id: str
    partition_id: str
    regime_id: str
    delivery_day: str
    topology: str
    mtu_minutes: int
    context_start_index: int
    target_start_index: int
    context_length: int
    horizon: int
    target_start_utc: str
    target_end_utc: str
    decision_cutoff_utc: str

    def __post_init__(self) -> None:
        for label in ("origin_id", "partition_id", "regime_id", "topology"):
            value = getattr(self, label)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, value.strip())
        try:
            parsed_day = date.fromisoformat(self.delivery_day)
        except ValueError as exc:
            raise ValueError("delivery_day must be YYYY-MM-DD.") from exc
        object.__setattr__(self, "delivery_day", parsed_day.isoformat())
        if self.topology not in {"normal", "dst_short", "dst_long"}:
            raise ValueError("topology must be normal, dst_short, or dst_long.")
        for label in (
            "mtu_minutes",
            "context_start_index",
            "target_start_index",
            "context_length",
            "horizon",
        ):
            value = getattr(self, label)
            if type(value) is not int:
                raise TypeError(f"{label} must be an integer.")
        if self.mtu_minutes < 1 or self.context_length < 1 or self.horizon < 1:
            raise ValueError("mtu_minutes, context_length, and horizon must be positive.")
        if self.context_start_index < 0 or self.target_start_index < 0:
            raise ValueError("context/target indices must be non-negative.")
        if self.target_start_index - self.context_start_index != self.context_length:
            raise ValueError("origin context geometry is inconsistent.")
        for label in ("target_start_utc", "target_end_utc", "decision_cutoff_utc"):
            value = pd.Timestamp(getattr(self, label))
            if value.tzinfo is None:
                raise ValueError(f"{label} must be timezone-aware.")
            object.__setattr__(self, label, value.tz_convert("UTC").isoformat())
        if pd.Timestamp(self.target_end_utc) <= pd.Timestamp(self.target_start_utc):
            raise ValueError("target_end_utc must follow target_start_utc.")
        if pd.Timestamp(self.decision_cutoff_utc) >= pd.Timestamp(self.target_start_utc):
            raise ValueError("decision cutoff must precede target delivery start.")

    def to_dict(self) -> dict[str, object]:
        return {
            "origin_id": self.origin_id,
            "partition_id": self.partition_id,
            "regime_id": self.regime_id,
            "delivery_day": self.delivery_day,
            "topology": self.topology,
            "mtu_minutes": self.mtu_minutes,
            "context_start_index": self.context_start_index,
            "target_start_index": self.target_start_index,
            "context_length": self.context_length,
            "horizon": self.horizon,
            "target_start_utc": self.target_start_utc,
            "target_end_utc": self.target_end_utc,
            "decision_cutoff_utc": self.decision_cutoff_utc,
        }


@dataclass(frozen=True)
class ElectricityBenchmarkProtocolManifest:
    freeze_id: str
    freeze_sha256: str
    partition_revisions: tuple[tuple[str, str], ...]
    origins: tuple[ElectricityBenchmarkOrigin, ...]
    baselines: tuple[ElectricityBenchmarkBaseline, ...]
    metrics: tuple[str, ...] = _METRICS
    schema_version: int = _SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != _SCHEMA_VERSION:
            raise ValueError(f"benchmark protocol schema_version must be {_SCHEMA_VERSION}.")
        validate_sha256_hex(self.freeze_sha256, label="freeze_sha256")
        if self.freeze_id != f"sha256:{self.freeze_sha256}":
            raise ValueError("freeze_id must be derived from freeze_sha256.")
        revisions = tuple(sorted(self.partition_revisions))
        if not revisions or len(revisions) != len({key for key, _ in revisions}):
            raise ValueError("partition_revisions must be non-empty and unique.")
        for partition_id, revision in revisions:
            if not partition_id:
                raise ValueError("partition_id must be non-empty.")
            if not revision.startswith("sha256:"):
                raise ValueError("partition revision must use sha256:<hex> form.")
            validate_sha256_hex(revision.removeprefix("sha256:"), label="data_revision")
        object.__setattr__(self, "partition_revisions", revisions)

        origins = tuple(self.origins)
        if not origins:
            raise ValueError("benchmark protocol requires at least one origin.")
        if len({item.origin_id for item in origins}) != len(origins):
            raise ValueError("benchmark origin_id values must be unique.")
        ordering = tuple((item.partition_id, item.target_start_index) for item in origins)
        if ordering != tuple(sorted(ordering)):
            raise ValueError("benchmark origins must be ordered by partition and target index.")
        object.__setattr__(self, "origins", origins)

        baselines = tuple(sorted(self.baselines, key=lambda item: item.baseline_id))
        if not baselines or len({item.baseline_id for item in baselines}) != len(baselines):
            raise ValueError("benchmark baselines must be non-empty and unique.")
        object.__setattr__(self, "baselines", baselines)

        metrics = tuple(str(value).strip() for value in self.metrics)
        if metrics != _METRICS:
            raise ValueError(f"A7 v1 metrics must be exactly {_METRICS!r}.")
        object.__setattr__(self, "metrics", metrics)

    @property
    def origin_schedule_sha256(self) -> str:
        return fingerprint_json(
            {
                "schema_version": self.schema_version,
                "origins": [item.to_dict() for item in self.origins],
            }
        )

    def identity_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "station": "A7_rolling_origin_benchmark_protocol",
            "freeze_id": self.freeze_id,
            "freeze_sha256": self.freeze_sha256,
            "partition_revisions": dict(self.partition_revisions),
            "origin_policy": {
                "unit": "one Europe/Berlin local delivery day",
                "eligibility": "target_start_index >= fixed partition-native context_length",
                "context_lengths": dict(_CONTEXT_BY_PARTITION),
                "dst_policy": (
                    "preserve physical market-day horizon; "
                    "no padding/deletion/resampling"
                ),
                "cross_regime_context": "forbidden",
            },
            "origin_schedule_sha256": self.origin_schedule_sha256,
            "origins": [item.to_dict() for item in self.origins],
            "baselines": [item.to_dict() for item in self.baselines],
            "metrics": list(self.metrics),
            "aggregation": {
                "partition_primary": "native_mtu_micro_from_sufficient_statistics",
                "daily_secondary": "unweighted_delivery_day_macro",
                "dst_diagnostics": "partition_x_topology_native_mtu_micro",
                "cross_resolution_auxiliary": "physical_duration_weighted_micro",
                "cross_resolution_native_row_micro": "forbidden",
            },
            "failure_accounting": {
                "expected_matrix": "all origin_id x baseline_id pairs materialized before scoring",
                "statuses": ["computed", "forecast_failed", "evaluation_failed"],
                "silent_drop": "forbidden",
                "strict_baseline_closure": "all expected cells computed",
            },
        }

    @property
    def protocol_sha256(self) -> str:
        return fingerprint_json(self.identity_payload())

    @property
    def protocol_id(self) -> str:
        return f"sha256:{self.protocol_sha256}"

    def origin_summary(self) -> dict[str, Any]:
        partitions: dict[str, dict[str, Any]] = {}
        for partition_id in sorted({item.partition_id for item in self.origins}):
            items = [item for item in self.origins if item.partition_id == partition_id]
            topology_counts = {
                topology: sum(item.topology == topology for item in items)
                for topology in ("normal", "dst_short", "dst_long")
            }
            partitions[partition_id] = {
                "origin_count": len(items),
                "target_mtu_count": sum(item.horizon for item in items),
                "first_delivery_day": items[0].delivery_day,
                "last_delivery_day": items[-1].delivery_day,
                "context_length": items[0].context_length,
                "mtu_minutes": items[0].mtu_minutes,
                "topology_counts": topology_counts,
            }
        return {
            "origin_count": len(self.origins),
            "target_mtu_count": sum(item.horizon for item in self.origins),
            "partitions": partitions,
        }

    def to_dict(self) -> dict[str, Any]:
        """Return the compact committed representation of the frozen protocol.

        The 945-origin schedule remains part of ``protocol_sha256`` through
        ``identity_payload``. The committed JSON stores only its digest and audited
        summary because the exact schedule is deterministically regenerated from A1/A5.
        This keeps the repository manifest reviewable without weakening protocol identity.
        """

        identity = self.identity_payload()
        identity.pop("origins")
        identity["origin_summary"] = self.origin_summary()
        return {
            "protocol_id": self.protocol_id,
            "protocol_sha256": self.protocol_sha256,
            **identity,
        }


def _topology(horizon: int, mtu_minutes: int) -> str:
    normal = 1440 // mtu_minutes
    if horizon == normal:
        return "normal"
    if horizon == normal - 60 // mtu_minutes:
        return "dst_short"
    if horizon == normal + 60 // mtu_minutes:
        return "dst_long"
    raise ValueError(
        f"unexpected delivery-day horizon {horizon} for {mtu_minutes}-minute MTU."
    )


def _baseline_suite(mtu_by_partition: dict[str, int]) -> tuple[ElectricityBenchmarkBaseline, ...]:
    if set(mtu_by_partition) != {"h60", "m15"}:
        raise ValueError("A7 v1 requires exactly h60 and m15 partitions.")
    # Seasonal periods are partition-specific at execution. The protocol stores
    # semantic day/week seasonality, then resolves it against native MTU minutes.
    return (
        ElectricityBenchmarkBaseline("daily_seasonal_naive", "seasonal_naive", "daily"),
        ElectricityBenchmarkBaseline("last_value", "last_value", None),
        ElectricityBenchmarkBaseline("weekly_seasonal_naive", "seasonal_naive", "weekly"),
    )


def baseline_period_for_partition(
    baseline: ElectricityBenchmarkBaseline,
    *,
    mtu_minutes: int,
) -> int | None:
    if baseline.baseline_id == "last_value":
        return None
    daily = 1440 // mtu_minutes
    if baseline.baseline_id == "daily_seasonal_naive":
        return daily
    if baseline.baseline_id == "weekly_seasonal_naive":
        return 7 * daily
    raise ValueError(f"unsupported A7 baseline_id: {baseline.baseline_id!r}.")


def build_de_lu_benchmark_protocol(
    freeze: ElectricityDatasetFreezeManifest,
    *,
    scope: ElectricityMarketScope = DE_LU_DAY_AHEAD_SCOPE,
) -> ElectricityBenchmarkProtocolManifest:
    """Derive the model-independent A7 schedule from immutable A1/A5 truth."""

    if not isinstance(freeze, ElectricityDatasetFreezeManifest):
        raise TypeError("freeze must be an ElectricityDatasetFreezeManifest.")
    if freeze.scope_id != scope.scope_id or freeze.bidding_zone != scope.bidding_zone:
        raise ValueError("A7 freeze does not match the DE-LU market scope.")
    if freeze.market_timezone != scope.market_timezone:
        raise ValueError("A7 freeze market timezone does not match A1 scope.")

    partition_revisions: list[tuple[str, str]] = []
    origins: list[ElectricityBenchmarkOrigin] = []
    mtu_by_partition: dict[str, int] = {}

    for partition in freeze.partitions:
        context_length = _CONTEXT_BY_PARTITION.get(partition.partition_id)
        if context_length is None:
            raise ValueError(
                f"A7 v1 has no frozen context policy for partition {partition.partition_id!r}."
            )
        partition_revisions.append(
            (partition.partition_id, partition.dataset_manifest.data_revision)
        )
        calendar = market_calendar(
            scope,
            start_delivery_day=partition.start_delivery_day,
            end_delivery_day=partition.end_delivery_day,
        )
        mtu_values = set(int(value) for value in calendar["mtu_minutes"].unique())
        if len(mtu_values) != 1:
            raise ValueError("one A5 partition must contain exactly one native MTU.")
        mtu_minutes = mtu_values.pop()
        mtu_by_partition[partition.partition_id] = mtu_minutes
        if len(calendar) != partition.dataset_manifest.row_count:
            raise ValueError("A7 A1 calendar row count does not match A5 partition manifest.")

        grouped_days = calendar.groupby("delivery_day", sort=False).groups
        for delivery_day, positions_raw in grouped_days.items():
            positions = list(positions_raw)
            start = int(positions[0])
            end = int(positions[-1]) + 1
            if start < context_length:
                continue
            day_frame = calendar.iloc[start:end]
            horizon = end - start
            if start - context_length < 0:
                raise AssertionError("A7 context would cross the partition boundary.")
            decision = day_ahead_decision_for_delivery_day(scope, str(delivery_day))
            origins.append(
                ElectricityBenchmarkOrigin(
                    origin_id=f"{partition.partition_id}:{delivery_day}",
                    partition_id=partition.partition_id,
                    regime_id=str(day_frame["regime_id"].iloc[0]),
                    delivery_day=str(delivery_day),
                    topology=_topology(horizon, mtu_minutes),
                    mtu_minutes=mtu_minutes,
                    context_start_index=start - context_length,
                    target_start_index=start,
                    context_length=context_length,
                    horizon=horizon,
                    target_start_utc=pd.Timestamp(
                        day_frame["delivery_start_utc"].iloc[0]
                    ).tz_convert("UTC").isoformat(),
                    target_end_utc=pd.Timestamp(
                        day_frame["delivery_end_utc"].iloc[-1]
                    ).tz_convert("UTC").isoformat(),
                    decision_cutoff_utc=decision.information_cutoff.isoformat(),
                )
            )

    return ElectricityBenchmarkProtocolManifest(
        freeze_id=freeze.freeze_id,
        freeze_sha256=freeze.freeze_sha256,
        partition_revisions=tuple(partition_revisions),
        origins=tuple(origins),
        baselines=_baseline_suite(mtu_by_partition),
    )


def benchmark_protocol_from_payload(
    payload: dict[str, Any],
    *,
    freeze: ElectricityDatasetFreezeManifest | None = None,
) -> ElectricityBenchmarkProtocolManifest:
    """Parse a committed A7 protocol manifest and reconstruct exact origin truth.

    A7 v1 commits a compact manifest: the complete 945-origin schedule is regenerated
    deterministically from A1/A5, then checked against the committed schedule digest,
    summary, and protocol identity. Legacy full manifests that still contain ``origins``
    remain parseable for development migration.
    """

    if not isinstance(payload, dict):
        raise TypeError("benchmark protocol payload must be a dict.")
    if payload.get("station") != "A7_rolling_origin_benchmark_protocol":
        raise ValueError("benchmark protocol payload has wrong station.")

    origins_raw = payload.get("origins")
    if isinstance(origins_raw, list):
        revisions = payload.get("partition_revisions")
        baselines_raw = payload.get("baselines")
        if not isinstance(revisions, dict) or not isinstance(baselines_raw, list):
            raise ValueError("legacy benchmark protocol payload is malformed.")
        protocol = ElectricityBenchmarkProtocolManifest(
            freeze_id=str(payload["freeze_id"]),
            freeze_sha256=str(payload["freeze_sha256"]),
            partition_revisions=tuple((str(k), str(v)) for k, v in revisions.items()),
            origins=tuple(ElectricityBenchmarkOrigin(**item) for item in origins_raw),
            baselines=tuple(ElectricityBenchmarkBaseline(**item) for item in baselines_raw),
            metrics=tuple(str(value) for value in payload["metrics"]),
            schema_version=int(payload["schema_version"]),
        )
        if payload.get("origin_schedule_sha256") != protocol.origin_schedule_sha256:
            raise ValueError("declared origin_schedule_sha256 is inconsistent.")
        if payload.get("protocol_sha256") != protocol.protocol_sha256:
            raise ValueError("declared protocol_sha256 is inconsistent.")
        if payload.get("protocol_id") != protocol.protocol_id:
            raise ValueError("declared protocol_id is inconsistent.")
        return protocol

    if freeze is None:
        raise ValueError(
            "compact A7 protocol manifests require the committed A5 freeze for exact "
            "schedule reconstruction."
        )
    protocol = build_de_lu_benchmark_protocol(freeze)
    expected = protocol.to_dict()
    if payload != expected:
        raise ValueError(
            "committed compact A7 protocol does not match the schedule regenerated "
            "from A1/A5 truth."
        )
    return protocol
