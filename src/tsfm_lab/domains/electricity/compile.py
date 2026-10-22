from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Mapping
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import fingerprint_json
from tsfm_lab.data.dataset import ForecastDataset, SeriesKey
from tsfm_lab.domains.electricity.data import (
    ElectricityDatasetManifest,
    electricity_dataset_content_fingerprint,
    validate_electricity_dataset_revision,
)
from tsfm_lab.domains.electricity.decision import (
    ElectricityDayAheadDecision,
    SelectedFeatureSnapshot,
    electricity_snapshot_archive_fingerprint,
    select_latest_feature_snapshots,
    snapshot_selection_fingerprint,
)
from tsfm_lab.protocol.request import ForecastRequest, build_forecast_request
from tsfm_lab.protocol.window import ForecastWindow, materialize_window
from tsfm_lab.tasks.availability import (
    FeatureAvailabilityKind,
    FeatureAvailabilityRule,
    InformationAvailabilityContract,
)
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


@dataclass
class ElectricityDayAheadCompilation:
    """Auditable result of compiling one market decision into canonical protocol truth."""

    decision: ElectricityDayAheadDecision
    task: ForecastTaskSpec
    window: ForecastWindow
    request: ForecastRequest
    snapshot_archive_sha256: str | None
    selected_snapshots: tuple[SelectedFeatureSnapshot, ...]
    snapshot_selection_sha256: str
    source_publication_delay_ns: tuple[tuple[str, int], ...]
    effective_history_lag_steps: tuple[tuple[str, int], ...]


def _normalize_feature_partition(
    dataset: ForecastDataset,
    *,
    snapshot_features: tuple[str, ...],
    deterministic_future_features: tuple[str, ...],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    snapshot_set = set(snapshot_features)
    deterministic_set = set(deterministic_future_features)
    if len(snapshot_set) != len(snapshot_features):
        raise ValueError("snapshot_features must not contain duplicates.")
    if len(deterministic_set) != len(deterministic_future_features):
        raise ValueError("deterministic_future_features must not contain duplicates.")
    if snapshot_set & deterministic_set:
        raise ValueError("snapshot_features and deterministic_future_features must not overlap.")

    declared = set(dataset.spec.future_covariates)
    classified = snapshot_set | deterministic_set
    if classified != declared:
        missing = sorted(declared - classified)
        extra = sorted(classified - declared)
        raise ValueError(
            "every future covariate must be classified exactly once as snapshot-backed "
            f"or deterministic; missing={missing}, extra={extra}."
        )

    snapshot = tuple(
        feature for feature in dataset.spec.future_covariates if feature in snapshot_set
    )
    deterministic = tuple(
        feature for feature in dataset.spec.future_covariates if feature in deterministic_set
    )
    return snapshot, deterministic


def _normalize_publication_delays(
    dataset: ForecastDataset,
    values: Mapping[str, object] | None,
) -> dict[str, pd.Timedelta]:
    raw = {} if values is None else dict(values)
    expected = set(dataset.spec.past_covariates)
    actual = set(raw)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ValueError(
            "observed_publication_delays must classify every past covariate exactly "
            f"once; missing={missing}, extra={extra}."
        )

    result: dict[str, pd.Timedelta] = {}
    for feature in dataset.spec.past_covariates:
        value = raw[feature]
        if isinstance(value, timedelta):
            delay = pd.Timedelta(value)
        else:
            try:
                delay = pd.Timedelta(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"publication delay for {feature!r} must be timedelta-like."
                ) from exc
        if pd.isna(delay) or delay < pd.Timedelta(0):
            raise ValueError(f"publication delay for {feature!r} must be non-negative.")
        result[feature] = delay
    return result


def _verify_manifest(
    dataset: ForecastDataset,
    manifest: ElectricityDatasetManifest,
) -> None:
    if not isinstance(manifest, ElectricityDatasetManifest):
        raise TypeError("manifest must be an ElectricityDatasetManifest.")
    if manifest.dataset_id != dataset.spec.dataset_id:
        raise ValueError("manifest dataset_id does not match dataset.spec.dataset_id.")

    content_sha256 = electricity_dataset_content_fingerprint(
        dataset,
        normalization_version=manifest.normalization_version,
    )
    if content_sha256 != manifest.content_sha256:
        raise ValueError("manifest content_sha256 does not match normalized electricity table.")
    if dataset.spec.data_revision != manifest.data_revision:
        raise ValueError("manifest data_revision does not match dataset.spec.data_revision.")

    validate_electricity_dataset_revision(
        dataset,
        normalization_version=manifest.normalization_version,
        semantic_input_digests=manifest.semantic_input_digests,
    )


def _verify_bidding_zone(
    dataset: ForecastDataset,
    decision: ElectricityDayAheadDecision,
    series_key: SeriesKey,
) -> None:
    identity = dict(zip(dataset.spec.series_id_columns, series_key))
    identity.update(dataset.static_values(series_key))
    for field in ("bidding_zone", "zone"):
        if field in identity:
            if str(identity[field]) != decision.bidding_zone:
                raise ValueError(
                    f"series {field}={identity[field]!r} does not match decision "
                    f"bidding_zone={decision.bidding_zone!r}."
                )
            return


def _delivery_block(
    dataset: ForecastDataset,
    decision: ElectricityDayAheadDecision,
    series_key: SeriesKey,
    *,
    block_index=None,
) -> tuple[int, int, pd.DatetimeIndex]:
    spec = dataset.spec
    if spec.time_column is None or spec.frequency is None or spec.timezone is None:
        raise ValueError(
            "electricity day-ahead compilation requires time_column, frequency, and timezone."
        )
    if spec.timezone != decision.market_timezone:
        raise ValueError(
            "dataset timezone must equal the decision market_timezone for delivery-day compilation."
        )

    series = dataset.series_frame(series_key)
    times = series[spec.time_column]
    if block_index is None:
        local_times = times.dt.tz_convert(ZoneInfo(decision.market_timezone))
        delivery_mask = local_times.dt.strftime("%Y-%m-%d").eq(decision.delivery_day)
        positions = np.flatnonzero(delivery_mask.to_numpy())
    else:
        positions = np.asarray(block_index.get((series_key, decision.delivery_day), ()), dtype=int)
    if positions.size == 0:
        raise ValueError("dataset contains no rows for the requested local delivery day.")
    start = int(positions[0])
    end = int(positions[-1]) + 1
    if not np.array_equal(positions, np.arange(start, end)):
        raise ValueError("delivery-day rows must form one contiguous series block.")
    if start < 1:
        raise ValueError("day-ahead compilation requires history before the delivery day.")

    local_start = pd.Timestamp(decision.delivery_day, tz=decision.market_timezone)
    local_end = local_start + pd.DateOffset(days=1)
    expected = pd.date_range(
        local_start,
        local_end,
        freq=spec.frequency,
        inclusive="left",
    )
    actual = pd.DatetimeIndex(times.iloc[start:end]).tz_convert("UTC")
    expected_utc = expected.tz_convert("UTC")
    if not actual.equals(expected_utc):
        raise ValueError(
            "delivery-day rows do not exactly cover the market-day grid; partial, extra, "
            "or shifted intervals are not allowed."
        )
    return start, end, expected


def _context_start(target_start: int, context_length: int | None) -> int:
    if context_length is None:
        return 0
    return max(0, target_start - context_length)


def _effective_history_lags(
    dataset: ForecastDataset,
    decision: ElectricityDayAheadDecision,
    series_key: SeriesKey,
    *,
    target_start: int,
    context_length: int | None,
    publication_delays: Mapping[str, pd.Timedelta],
) -> dict[str, int]:
    if dataset.spec.time_column is None:
        raise ValueError("electricity day-ahead compilation requires time_column.")
    start = _context_start(target_start, context_length)
    series = dataset.series_frame(series_key)
    history_times = pd.DatetimeIndex(
        series.iloc[start:target_start][dataset.spec.time_column]
    ).tz_convert("UTC")

    result: dict[str, int] = {}
    for feature in dataset.spec.past_covariates:
        latest_visible = decision.information_cutoff - publication_delays[feature]
        unavailable = int((history_times > latest_visible).sum())
        if unavailable:
            suffix = history_times[-unavailable:]
            if not bool((suffix > latest_visible).all()):
                raise AssertionError("computed electricity visibility mask is not a suffix.")
        result[feature] = unavailable
    return result


def _availability_contract(
    dataset: ForecastDataset,
    *,
    horizon: int,
    effective_lags: Mapping[str, int],
) -> InformationAvailabilityContract:
    rules: list[FeatureAvailabilityRule] = []
    rules.extend(
        FeatureAvailabilityRule(
            feature=feature,
            kind=FeatureAvailabilityKind.TARGET,
            publication_lag_steps=0,
            max_future_steps=0,
        )
        for feature in dataset.spec.target_columns
    )
    rules.extend(
        FeatureAvailabilityRule(
            feature=feature,
            kind=FeatureAvailabilityKind.OBSERVED,
            publication_lag_steps=effective_lags[feature],
            max_future_steps=0,
        )
        for feature in dataset.spec.past_covariates
    )
    rules.extend(
        FeatureAvailabilityRule(
            feature=feature,
            kind=FeatureAvailabilityKind.KNOWN_FUTURE,
            publication_lag_steps=0,
            max_future_steps=horizon,
        )
        for feature in dataset.spec.future_covariates
    )
    rules.extend(
        FeatureAvailabilityRule(
            feature=feature,
            kind=FeatureAvailabilityKind.STATIC,
            publication_lag_steps=0,
            max_future_steps=None,
        )
        for feature in dataset.spec.static_features
    )
    return InformationAvailabilityContract(tuple(rules))


def _verify_snapshot_values(
    dataset: ForecastDataset,
    series_key: SeriesKey,
    *,
    visible_start: int,
    target_end: int,
    snapshot_features: tuple[str, ...],
    selected: tuple[SelectedFeatureSnapshot, ...],
) -> None:
    """Verify every model-visible snapshot-backed history/future value against provenance."""

    if not snapshot_features:
        return
    if dataset.spec.time_column is None:
        raise ValueError("electricity day-ahead compilation requires time_column.")

    series = dataset.series_frame(series_key)
    visible = series.iloc[visible_start:target_end]
    times = pd.DatetimeIndex(visible[dataset.spec.time_column]).tz_convert("UTC")
    selected_by_key = {(item.feature, item.valid_time_utc): item for item in selected}

    for feature in snapshot_features:
        values = pd.to_numeric(visible[feature], errors="coerce").to_numpy(dtype=np.float64)
        if not np.isfinite(values).all():
            raise ValueError(f"model-visible snapshot-backed feature {feature!r} must be finite.")
        for valid_time, value in zip(times, values):
            key = (feature, valid_time.isoformat())
            item = selected_by_key.get(key)
            if item is None:
                raise ValueError(
                    "selected snapshot evidence is incomplete for model-visible history/future."
                )
            if float(value).hex() != float(item.value).hex():
                raise ValueError(
                    "dataset model-visible value does not match the latest cutoff-safe "
                    f"snapshot for feature={feature!r}, valid_time={valid_time.isoformat()!r}."
                )


def _compile_verified_request(
    dataset: ForecastDataset,
    manifest: ElectricityDatasetManifest,
    decision: ElectricityDayAheadDecision,
    *,
    base_task_id: str,
    series_key: SeriesKey = (),
    snapshots: pd.DataFrame | None = None,
    snapshot_features: tuple[str, ...] = (),
    deterministic_future_features: tuple[str, ...] = (),
    observed_publication_delays: Mapping[str, object] | None = None,
    context_length: int | None = None,
    quantiles: tuple[float, ...] = (0.1, 0.5, 0.9),
    _block_index=None,
) -> ElectricityDayAheadCompilation:
    """Compile one day-ahead market decision into the existing canonical runtime.

    The compiler never injects or overwrites model-visible values. Snapshot-backed
    covariates must match the latest revision available at the market information
    cutoff for every model-visible history and target-horizon timestamp, and the
    snapshot archive itself must be bound into the electricity dataset revision.
    Historical target values are treated as already-cleared day-ahead prices;
    observed covariates receive a cutoff-derived trailing visibility mask before the
    generic ``ForecastWindow`` is materialized.
    """

    if not isinstance(dataset, ForecastDataset):
        raise TypeError("dataset must be a ForecastDataset.")
    if not isinstance(decision, ElectricityDayAheadDecision):
        raise TypeError("decision must be an ElectricityDayAheadDecision.")
    if not isinstance(base_task_id, str) or not base_task_id.strip():
        raise ValueError("base_task_id must be a non-empty string.")
    if context_length is not None and (type(context_length) is not int or context_length < 1):
        raise ValueError("context_length must be None or a positive integer.")

    _verify_bidding_zone(dataset, decision, series_key)
    target_start, target_end, _ = _delivery_block(
        dataset,
        decision,
        series_key,
        block_index=_block_index,
    )
    horizon = target_end - target_start
    visible_start = _context_start(target_start, context_length)

    snapshot_features, deterministic_future_features = _normalize_feature_partition(
        dataset,
        snapshot_features=tuple(snapshot_features),
        deterministic_future_features=tuple(deterministic_future_features),
    )
    publication_delays = _normalize_publication_delays(
        dataset,
        observed_publication_delays,
    )

    snapshot_archive_sha256: str | None = None
    selected: tuple[SelectedFeatureSnapshot, ...] = ()
    if snapshot_features:
        if snapshots is None:
            raise ValueError("snapshot-backed future covariates require a snapshot archive.")
        snapshot_archive_sha256 = electricity_snapshot_archive_fingerprint(snapshots)
        if snapshot_archive_sha256 not in manifest.semantic_input_digests:
            raise ValueError(
                "snapshot archive digest is not bound into the electricity dataset revision."
            )
        if dataset.spec.time_column is None:
            raise ValueError("electricity day-ahead compilation requires time_column.")
        series = dataset.series_frame(series_key)
        visible_times = series.iloc[visible_start:target_end][dataset.spec.time_column]
        selected = select_latest_feature_snapshots(
            snapshots,
            decision,
            feature_names=snapshot_features,
            valid_times=visible_times,
        )
        _verify_snapshot_values(
            dataset,
            series_key,
            visible_start=visible_start,
            target_end=target_end,
            snapshot_features=snapshot_features,
            selected=selected,
        )
    elif snapshots is not None:
        raise ValueError(
            "snapshots were supplied but no future covariates are classified as snapshot-backed."
        )

    effective_lags = _effective_history_lags(
        dataset,
        decision,
        series_key,
        target_start=target_start,
        context_length=context_length,
        publication_delays=publication_delays,
    )
    availability = _availability_contract(
        dataset,
        horizon=horizon,
        effective_lags=effective_lags,
    )

    domain_contract = {
        "schema_version": 1,
        "decision": decision.identity_payload(),
        "snapshot_features": list(snapshot_features),
        "deterministic_future_features": list(deterministic_future_features),
        "observed_publication_delays_ns": {
            feature: int(publication_delays[feature].value)
            for feature in dataset.spec.past_covariates
        },
    }
    domain_fingerprint = fingerprint_json(domain_contract)
    task = ForecastTaskSpec(
        task_id=f"{base_task_id.strip()}@electricity:{domain_fingerprint}",
        dataset=dataset.spec,
        horizon=horizon,
        quantiles=quantiles,
        context_length=context_length,
        availability=availability,
    )

    series = dataset.series_frame(series_key)
    assert dataset.spec.time_column is not None
    target_timestamp = series.iloc[target_start][dataset.spec.time_column]
    origin = ForecastOrigin(
        target_start_index=target_start,
        timestamp=str(pd.Timestamp(target_timestamp).isoformat()),
        origin_id=f"origin-{target_start}",
    )
    window = materialize_window(dataset, task, origin, series_key=series_key)
    request = build_forecast_request(window, task)

    return ElectricityDayAheadCompilation(
        decision=decision,
        task=task,
        window=window,
        request=request,
        snapshot_archive_sha256=snapshot_archive_sha256,
        selected_snapshots=selected,
        snapshot_selection_sha256=snapshot_selection_fingerprint(decision, selected),
        source_publication_delay_ns=tuple(
            (feature, int(publication_delays[feature].value))
            for feature in dataset.spec.past_covariates
        ),
        effective_history_lag_steps=tuple(
            (feature, effective_lags[feature]) for feature in dataset.spec.past_covariates
        ),
    )


def compile_electricity_day_ahead_request(
    dataset: ForecastDataset,
    manifest: ElectricityDatasetManifest,
    decision: ElectricityDayAheadDecision,
    *,
    base_task_id: str,
    series_key: SeriesKey = (),
    snapshots: pd.DataFrame | None = None,
    snapshot_features: tuple[str, ...] = (),
    deterministic_future_features: tuple[str, ...] = (),
    observed_publication_delays: Mapping[str, object] | None = None,
    context_length: int | None = None,
    quantiles: tuple[float, ...] = (0.1, 0.5, 0.9),
):
    """Compile one decision, verifying the entire dataset on every call.

    This remains the semantic reference. Use ElectricityDayAheadCompiler for
    repeated decisions against an owned, once-verified dataset snapshot.
    """
    if not isinstance(dataset, ForecastDataset):
        raise TypeError("dataset must be a ForecastDataset.")
    _verify_manifest(dataset, manifest)
    return _compile_verified_request(
        dataset,
        manifest,
        decision,
        base_task_id=base_task_id,
        series_key=series_key,
        snapshots=snapshots,
        snapshot_features=snapshot_features,
        deterministic_future_features=deterministic_future_features,
        observed_publication_delays=observed_publication_delays,
        context_length=context_length,
        quantiles=quantiles,
    )


class ElectricityDayAheadCompiler:
    """Verify once, compile many without trusting a caller's mutable dataframe.

    The owned snapshot and private date index are not exposed by the API. Every
    decision still verifies the physical delivery grid and information contract
    through the same core as the one-shot reference compiler.
    """

    def __init__(self, dataset: ForecastDataset, manifest: ElectricityDatasetManifest):
        if not isinstance(dataset, ForecastDataset):
            raise TypeError("dataset must be a ForecastDataset.")
        self._dataset = ForecastDataset(dataset.spec, dataset.frame)
        _verify_manifest(self._dataset, manifest)
        self._manifest = manifest
        self._blocks = {}
        spec = self._dataset.spec
        if spec.time_column is None or spec.timezone is None:
            raise ValueError("electricity compilation requires time_column and timezone.")
        for key in self._dataset.series_keys():
            series = self._dataset.series_frame(key)
            days = series[spec.time_column].dt.tz_convert(spec.timezone).dt.strftime("%Y-%m-%d")
            for index, day in enumerate(days):
                self._blocks.setdefault((key, day), []).append(index)
        self._blocks = {key: tuple(positions) for key, positions in self._blocks.items()}

    def compile(self, decision: ElectricityDayAheadDecision, **kwargs):
        return _compile_verified_request(
            self._dataset, self._manifest, decision, _block_index=self._blocks, **kwargs
        )
