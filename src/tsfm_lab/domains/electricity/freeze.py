from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import fingerprint_json, validate_sha256_hex
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.domains.electricity.data import ElectricityDatasetManifest, build_electricity_dataset
from tsfm_lab.domains.electricity.information import (
    ElectricityFeatureInformationContract,
    InformationProtocol,
)
from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    ElectricityMarketScope,
    market_calendar,
)
from tsfm_lab.domains.electricity.smard import normalize_smard_day_ahead_prices
from tsfm_lab.domains.electricity.source import ElectricitySourceAsset
from tsfm_lab.tasks.dataset import DatasetSpec

_SCHEMA_VERSION = 1
_DEFAULT_FAMILY = "de_lu_day_ahead_price_v1"
_DEFAULT_NORMALIZATION = "smard-day-ahead-price-v1"
_DEFAULT_INFORMATION_FEATURES = ("calendar_market_structure", "lagged_day_ahead_price")
_STRUCTURE = (
    "scope_id",
    "bidding_zone",
    "delivery_start_utc",
    "delivery_end_utc",
    "delivery_day",
    "period_index",
    "regime_id",
    "mtu_minutes",
)


def _day(value: str | date, *, label: str) -> date:
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a date or ISO date string.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} must be an ISO date YYYY-MM-DD.") from exc


def market_scope_identity_payload(scope: ElectricityMarketScope) -> dict[str, object]:
    if not isinstance(scope, ElectricityMarketScope):
        raise TypeError("scope must be an ElectricityMarketScope.")
    return {
        "scope_id": scope.scope_id,
        "bidding_zone": scope.bidding_zone,
        "market_timezone": scope.market_timezone,
        "auction_name": scope.auction_name,
        "target_feature": scope.target_feature,
        "target_unit": scope.target_unit,
        "decision_cutoff_local_time": scope.decision_cutoff_local_time,
        "regimes": [
            {
                "regime_id": item.regime_id,
                "start_delivery_day": item.start_delivery_day,
                "end_delivery_day": item.end_delivery_day,
                "mtu_minutes": item.mtu_minutes,
            }
            for item in scope.regimes
        ],
    }


def _information_payload(
    contracts: tuple[ElectricityFeatureInformationContract, ...],
    *,
    protocol: InformationProtocol,
    feature_ids: tuple[str, ...],
    source_asset_id: str,
    bidding_zone: str,
) -> dict[str, object]:
    by_id = {item.feature_id: item for item in contracts}
    if len(by_id) != len(contracts) or len(set(feature_ids)) != len(feature_ids):
        raise ValueError("information feature identities must be unique.")
    selected = []
    for feature_id in feature_ids:
        if feature_id not in by_id:
            raise ValueError(f"missing required information contract {feature_id!r}.")
        contract = by_id[feature_id]
        if contract.bidding_zone != bidding_zone:
            raise ValueError(f"information contract {feature_id!r} has wrong bidding zone.")
        admission = contract.admission_for(protocol)
        if not admission.allowed:
            raise ValueError(
                f"information contract {feature_id!r} is not admitted under "
                f"{protocol.value!r}: {admission.reason}"
            )
        selected.append(contract)
    lagged = by_id.get("lagged_day_ahead_price")
    if lagged is not None and lagged.source_asset_id != source_asset_id:
        raise ValueError("lagged price contract does not reference the frozen target source.")
    return {
        "schema_version": 1,
        "protocol": protocol.value,
        "contracts": [
            item.identity_payload() for item in sorted(selected, key=lambda x: x.feature_id)
        ],
    }


def _same(left: object, right: object) -> bool:
    if isinstance(left, (float, np.floating)) or isinstance(right, (float, np.floating)):
        return float(left).hex() == float(right).hex()
    if isinstance(left, pd.Timestamp) or isinstance(right, pd.Timestamp):
        return pd.Timestamp(left) == pd.Timestamp(right)
    return bool(left == right)


def _merge_exports(
    raw_paths: Sequence[str | Path],
    *,
    scope: ElectricityMarketScope,
) -> tuple[pd.DataFrame, dict[pd.Timestamp, tuple[str, ...]]]:
    if not raw_paths:
        raise ValueError("raw_paths must contain at least one SMARD export.")
    frames: list[pd.DataFrame] = []
    seen: set[str] = set()
    columns: tuple[str, ...] | None = None
    for path in raw_paths:
        normalized, evidence = normalize_smard_day_ahead_prices(path, scope=scope)
        if evidence.raw_sha256 in seen:
            raise ValueError(f"duplicate raw SMARD artifact SHA-256: {evidence.raw_sha256}.")
        seen.add(evidence.raw_sha256)
        current = tuple(normalized.columns)
        if columns is None:
            columns = current
        elif current != columns:
            raise ValueError("normalized SMARD exports have different canonical schemas.")
        tagged = normalized.copy()
        tagged["_source_sha256"] = evidence.raw_sha256
        frames.append(tagged)

    assert columns is not None
    combined = pd.concat(frames, ignore_index=True)
    provenance: dict[pd.Timestamp, tuple[str, ...]] = {}
    for start, group in combined.groupby("delivery_start_utc", sort=False):
        reference = group.iloc[0]
        for _, candidate in group.iloc[1:].iterrows():
            for column in columns:
                if not _same(reference[column], candidate[column]):
                    raise ValueError(
                        "overlapping normalized SMARD exports disagree at "
                        f"delivery_start_utc={pd.Timestamp(start).isoformat()}, "
                        f"column={column!r}."
                    )
        provenance[pd.Timestamp(start)] = tuple(sorted(set(group["_source_sha256"])))
    merged = (
        combined.sort_values("delivery_start_utc", kind="stable")
        .drop_duplicates("delivery_start_utc", keep="first")
        .loc[:, list(columns)]
        .reset_index(drop=True)
    )
    return merged, provenance


def _complete_range(
    merged: pd.DataFrame,
    *,
    scope: ElectricityMarketScope,
    start: date,
    end: date,
) -> pd.DataFrame:
    if end < start:
        raise ValueError("end_delivery_day must not precede start_delivery_day.")
    selected = merged.loc[
        merged["delivery_day"].between(start.isoformat(), end.isoformat())
    ].reset_index(drop=True)
    expected = market_calendar(scope, start_delivery_day=start, end_delivery_day=end)
    if not selected.loc[:, list(_STRUCTURE)].equals(expected.loc[:, list(_STRUCTURE)]):
        raise ValueError(
            "requested freeze range is not an exact complete A1 market grid; partial days, "
            "gaps, extras, shifted MTUs, or regime mismatches are not allowed."
        )
    target = pd.to_numeric(selected[scope.target_feature], errors="coerce").to_numpy(float)
    if not np.isfinite(target).all():
        raise ValueError("frozen target values must all be finite.")
    return selected


@dataclass(frozen=True)
class ElectricityDatasetPartitionFreeze:
    partition_id: str
    dataset_id: str
    regime_id: str
    frequency: str
    start_delivery_day: str
    end_delivery_day: str
    dataset_manifest: ElectricityDatasetManifest

    def __post_init__(self) -> None:
        for name in ("partition_id", "dataset_id", "regime_id", "frequency"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if _day(self.end_delivery_day, label="end_delivery_day") < _day(
            self.start_delivery_day, label="start_delivery_day"
        ):
            raise ValueError("partition end_delivery_day precedes start_delivery_day.")
        if self.dataset_manifest.dataset_id != self.dataset_id:
            raise ValueError("partition dataset_id does not match its dataset manifest.")

    def to_dict(self) -> dict[str, object]:
        return {
            "partition_id": self.partition_id,
            "dataset_id": self.dataset_id,
            "regime_id": self.regime_id,
            "frequency": self.frequency,
            "start_delivery_day": self.start_delivery_day,
            "end_delivery_day": self.end_delivery_day,
            "dataset_manifest": self.dataset_manifest.to_dict(),
        }


@dataclass(frozen=True)
class ElectricityDatasetFreezeManifest:
    dataset_family_id: str
    scope_id: str
    bidding_zone: str
    market_timezone: str
    target_feature: str
    target_unit: str
    source_asset_id: str
    information_protocol: InformationProtocol
    information_feature_ids: tuple[str, ...]
    start_delivery_day: str
    end_delivery_day: str
    normalization_version: str
    market_scope_sha256: str
    information_contract_sha256: str
    source_asset_sha256: str
    source_artifact_digests: tuple[str, ...]
    partitions: tuple[ElectricityDatasetPartitionFreeze, ...]
    schema_version: int = _SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != _SCHEMA_VERSION:
            raise ValueError(f"dataset freeze schema_version must be {_SCHEMA_VERSION}.")
        for name in (
            "dataset_family_id",
            "scope_id",
            "bidding_zone",
            "market_timezone",
            "target_feature",
            "target_unit",
            "source_asset_id",
            "normalization_version",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        object.__setattr__(
            self,
            "information_protocol",
            InformationProtocol(self.information_protocol),
        )
        feature_ids = tuple(sorted(self.information_feature_ids))
        if not feature_ids or len(feature_ids) != len(set(feature_ids)):
            raise ValueError("information_feature_ids must be non-empty and unique.")
        object.__setattr__(self, "information_feature_ids", feature_ids)
        if _day(self.end_delivery_day, label="end_delivery_day") < _day(
            self.start_delivery_day, label="start_delivery_day"
        ):
            raise ValueError("freeze end_delivery_day precedes start_delivery_day.")
        for name in (
            "market_scope_sha256",
            "information_contract_sha256",
            "source_asset_sha256",
        ):
            validate_sha256_hex(getattr(self, name), label=name)
        sources = tuple(sorted(set(self.source_artifact_digests)))
        if not sources:
            raise ValueError("source_artifact_digests must not be empty.")
        for digest in sources:
            validate_sha256_hex(digest, label="source_artifact_digest")
        object.__setattr__(self, "source_artifact_digests", sources)

        partitions = tuple(self.partitions)
        if not partitions or len({item.partition_id for item in partitions}) != len(partitions):
            raise ValueError("dataset freeze partitions must be non-empty and unique.")
        if partitions != tuple(sorted(partitions, key=lambda x: x.start_delivery_day)):
            raise ValueError("dataset freeze partitions must be chronological.")
        if partitions[0].start_delivery_day != self.start_delivery_day:
            raise ValueError("first partition must start at the freeze boundary.")
        if partitions[-1].end_delivery_day != self.end_delivery_day:
            raise ValueError("last partition must end at the freeze boundary.")
        for left, right in zip(partitions, partitions[1:]):
            if _day(right.start_delivery_day, label="start") != _day(
                left.end_delivery_day, label="end"
            ) + timedelta(days=1):
                raise ValueError("dataset freeze partitions must be contiguous by day.")

        semantic = tuple(
            sorted(
                {
                    self.market_scope_sha256,
                    self.information_contract_sha256,
                    self.source_asset_sha256,
                }
            )
        )
        partition_sources: set[str] = set()
        for partition in partitions:
            manifest = partition.dataset_manifest
            if manifest.normalization_version != self.normalization_version:
                raise ValueError("partition normalization version does not match freeze.")
            if manifest.semantic_input_digests != semantic:
                raise ValueError("partition semantic digests do not match freeze contracts.")
            partition_sources.update(manifest.source_artifact_digests)
        if tuple(sorted(partition_sources)) != sources:
            raise ValueError("freeze raw provenance must equal partition provenance union.")
        object.__setattr__(self, "partitions", partitions)

    def identity_payload(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "dataset_family_id": self.dataset_family_id,
            "scope_id": self.scope_id,
            "bidding_zone": self.bidding_zone,
            "market_timezone": self.market_timezone,
            "target_feature": self.target_feature,
            "target_unit": self.target_unit,
            "source_asset_id": self.source_asset_id,
            "information_protocol": self.information_protocol.value,
            "information_feature_ids": list(self.information_feature_ids),
            "start_delivery_day": self.start_delivery_day,
            "end_delivery_day": self.end_delivery_day,
            "normalization_version": self.normalization_version,
            "contract_digests": {
                "market_scope_sha256": self.market_scope_sha256,
                "information_contract_sha256": self.information_contract_sha256,
                "source_asset_sha256": self.source_asset_sha256,
            },
            "source_artifact_digests": list(self.source_artifact_digests),
            "partitions": [item.to_dict() for item in self.partitions],
        }

    @property
    def freeze_sha256(self) -> str:
        return fingerprint_json(self.identity_payload())

    @property
    def freeze_id(self) -> str:
        return f"sha256:{self.freeze_sha256}"

    def to_dict(self) -> dict[str, object]:
        return {
            "freeze_id": self.freeze_id,
            "freeze_sha256": self.freeze_sha256,
            **self.identity_payload(),
        }


@dataclass
class FrozenElectricityDatasetPartition:
    freeze: ElectricityDatasetPartitionFreeze
    dataset: ForecastDataset
    manifest: ElectricityDatasetManifest


@dataclass
class ElectricityDatasetFreezeBundle:
    manifest: ElectricityDatasetFreezeManifest
    partitions: tuple[FrozenElectricityDatasetPartition, ...]

    def partition_for_regime(self, regime_id: str) -> FrozenElectricityDatasetPartition:
        for partition in self.partitions:
            if partition.freeze.regime_id == regime_id:
                return partition
        raise KeyError(regime_id)


def freeze_smard_day_ahead_price_dataset(
    raw_paths: Sequence[str | Path],
    *,
    source_asset: ElectricitySourceAsset,
    information_contracts: tuple[ElectricityFeatureInformationContract, ...],
    start_delivery_day: str | date,
    end_delivery_day: str | date,
    scope: ElectricityMarketScope = DE_LU_DAY_AHEAD_SCOPE,
    dataset_family_id: str = _DEFAULT_FAMILY,
    normalization_version: str = _DEFAULT_NORMALIZATION,
    information_protocol: InformationProtocol | str = InformationProtocol.STRICT_HISTORICAL,
    information_feature_ids: tuple[str, ...] = _DEFAULT_INFORMATION_FEATURES,
) -> ElectricityDatasetFreezeBundle:
    """Freeze complete regime-native DE-LU target partitions from official SMARD exports."""

    if not isinstance(source_asset, ElectricitySourceAsset):
        raise TypeError("source_asset must be an ElectricitySourceAsset.")
    if source_asset.semantic_role != "target_truth":
        raise ValueError("A5 target freeze requires a target_truth source asset.")
    if source_asset.bidding_zone != scope.bidding_zone or source_asset.unit != scope.target_unit:
        raise ValueError("source asset does not match the market target contract.")
    if not dataset_family_id.strip() or not normalization_version.strip():
        raise ValueError("dataset family and normalization version must be non-empty.")

    protocol = InformationProtocol(information_protocol)
    start = _day(start_delivery_day, label="start_delivery_day")
    end = _day(end_delivery_day, label="end_delivery_day")
    scope_sha = fingerprint_json(market_scope_identity_payload(scope))
    source_sha = fingerprint_json(source_asset.identity_payload())
    information_sha = fingerprint_json(
        _information_payload(
            information_contracts,
            protocol=protocol,
            feature_ids=information_feature_ids,
            source_asset_id=source_asset.asset_id,
            bidding_zone=scope.bidding_zone,
        )
    )
    semantic = tuple(sorted({scope_sha, source_sha, information_sha}))
    merged, provenance = _merge_exports(raw_paths, scope=scope)
    selected = _complete_range(merged, scope=scope, start=start, end=end)

    runtime: list[FrozenElectricityDatasetPartition] = []
    frozen: list[ElectricityDatasetPartitionFreeze] = []
    for regime in scope.regimes:
        frame = selected.loc[selected["regime_id"].eq(regime.regime_id)].reset_index(drop=True)
        if frame.empty:
            continue
        partition_id = regime.regime_id.rsplit("_", 1)[-1]
        dataset_id = f"{dataset_family_id.strip()}_{partition_id}"
        frequency = f"{regime.mtu_minutes}min"
        source_digests = tuple(
            sorted(
                {
                    digest
                    for timestamp in frame["delivery_start_utc"]
                    for digest in provenance[pd.Timestamp(timestamp)]
                }
            )
        )
        spec = DatasetSpec(
            dataset_id=dataset_id,
            target_columns=(scope.target_feature,),
            frequency=frequency,
            timezone=scope.market_timezone,
            time_column="delivery_start_utc",
            series_id_columns=("bidding_zone",),
        )
        dataset, manifest = build_electricity_dataset(
            spec,
            frame,
            normalization_version=normalization_version.strip(),
            source_artifact_digests=source_digests,
            semantic_input_digests=semantic,
        )
        partition = ElectricityDatasetPartitionFreeze(
            partition_id=partition_id,
            dataset_id=dataset_id,
            regime_id=regime.regime_id,
            frequency=frequency,
            start_delivery_day=str(frame["delivery_day"].iloc[0]),
            end_delivery_day=str(frame["delivery_day"].iloc[-1]),
            dataset_manifest=manifest,
        )
        frozen.append(partition)
        runtime.append(FrozenElectricityDatasetPartition(partition, dataset, manifest))

    raw_digests = tuple(
        sorted(
            {
                digest
                for partition in frozen
                for digest in partition.dataset_manifest.source_artifact_digests
            }
        )
    )
    manifest = ElectricityDatasetFreezeManifest(
        dataset_family_id=dataset_family_id.strip(),
        scope_id=scope.scope_id,
        bidding_zone=scope.bidding_zone,
        market_timezone=scope.market_timezone,
        target_feature=scope.target_feature,
        target_unit=scope.target_unit,
        source_asset_id=source_asset.asset_id,
        information_protocol=protocol,
        information_feature_ids=information_feature_ids,
        start_delivery_day=start.isoformat(),
        end_delivery_day=end.isoformat(),
        normalization_version=normalization_version.strip(),
        market_scope_sha256=scope_sha,
        information_contract_sha256=information_sha,
        source_asset_sha256=source_sha,
        source_artifact_digests=raw_digests,
        partitions=tuple(frozen),
    )
    return ElectricityDatasetFreezeBundle(manifest, tuple(runtime))


def _dataset_manifest(payload: dict[str, object]) -> ElectricityDatasetManifest:
    manifest = ElectricityDatasetManifest(
        dataset_id=payload["dataset_id"],  # type: ignore[arg-type]
        normalization_version=payload["normalization_version"],  # type: ignore[arg-type]
        content_sha256=payload["content_sha256"],  # type: ignore[arg-type]
        row_count=payload["row_count"],  # type: ignore[arg-type]
        columns=tuple(payload["columns"]),  # type: ignore[arg-type]
        source_artifact_digests=tuple(payload["source_artifact_digests"]),  # type: ignore[arg-type]
        semantic_input_digests=tuple(payload["semantic_input_digests"]),  # type: ignore[arg-type]
        schema_version=payload["schema_version"],  # type: ignore[arg-type]
    )
    if payload.get("revision_sha256") != manifest.revision_sha256:
        raise ValueError("declared partition revision_sha256 is inconsistent.")
    if payload.get("data_revision") != manifest.data_revision:
        raise ValueError("declared partition data_revision is inconsistent.")
    return manifest


def electricity_dataset_freeze_manifest_from_payload(
    payload: dict[str, object],
) -> ElectricityDatasetFreezeManifest:
    """Parse and verify a committed A5 freeze manifest without requiring raw data."""

    if not isinstance(payload, dict):
        raise TypeError("dataset freeze payload must be a dict.")
    digests = payload.get("contract_digests")
    raw_partitions = payload.get("partitions")
    info_ids = payload.get("information_feature_ids")
    source_digests = payload.get("source_artifact_digests")
    if not isinstance(digests, dict) or not isinstance(raw_partitions, list):
        raise ValueError("dataset freeze contract digests or partitions are malformed.")
    if not isinstance(info_ids, list) or not isinstance(source_digests, list):
        raise ValueError("dataset freeze information/provenance lists are malformed.")

    partitions = []
    for item in raw_partitions:
        if not isinstance(item, dict) or not isinstance(item.get("dataset_manifest"), dict):
            raise ValueError("dataset freeze partition is malformed.")
        partitions.append(
            ElectricityDatasetPartitionFreeze(
                partition_id=item["partition_id"],  # type: ignore[arg-type]
                dataset_id=item["dataset_id"],  # type: ignore[arg-type]
                regime_id=item["regime_id"],  # type: ignore[arg-type]
                frequency=item["frequency"],  # type: ignore[arg-type]
                start_delivery_day=item["start_delivery_day"],  # type: ignore[arg-type]
                end_delivery_day=item["end_delivery_day"],  # type: ignore[arg-type]
                dataset_manifest=_dataset_manifest(item["dataset_manifest"]),
            )
        )

    freeze = ElectricityDatasetFreezeManifest(
        dataset_family_id=payload["dataset_family_id"],  # type: ignore[arg-type]
        scope_id=payload["scope_id"],  # type: ignore[arg-type]
        bidding_zone=payload["bidding_zone"],  # type: ignore[arg-type]
        market_timezone=payload["market_timezone"],  # type: ignore[arg-type]
        target_feature=payload["target_feature"],  # type: ignore[arg-type]
        target_unit=payload["target_unit"],  # type: ignore[arg-type]
        source_asset_id=payload["source_asset_id"],  # type: ignore[arg-type]
        information_protocol=payload["information_protocol"],  # type: ignore[arg-type]
        information_feature_ids=tuple(info_ids),  # type: ignore[arg-type]
        start_delivery_day=payload["start_delivery_day"],  # type: ignore[arg-type]
        end_delivery_day=payload["end_delivery_day"],  # type: ignore[arg-type]
        normalization_version=payload["normalization_version"],  # type: ignore[arg-type]
        market_scope_sha256=digests["market_scope_sha256"],  # type: ignore[arg-type]
        information_contract_sha256=(
            digests["information_contract_sha256"]  # type: ignore[arg-type]
        ),
        source_asset_sha256=digests["source_asset_sha256"],  # type: ignore[arg-type]
        source_artifact_digests=tuple(source_digests),  # type: ignore[arg-type]
        partitions=tuple(partitions),
        schema_version=payload["schema_version"],  # type: ignore[arg-type]
    )
    if payload.get("freeze_sha256") != freeze.freeze_sha256:
        raise ValueError("declared dataset freeze_sha256 is inconsistent.")
    if payload.get("freeze_id") != freeze.freeze_id:
        raise ValueError("declared dataset freeze_id is inconsistent.")
    return freeze
