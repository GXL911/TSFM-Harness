"""Electricity-market domain compiler and validation helpers."""

from tsfm_lab.domains.electricity.capture import (
    RawCaptureRecord,
    raw_capture_record_from_dict,
    record_raw_capture,
)
from tsfm_lab.domains.electricity.compile import (
    ElectricityDayAheadCompilation,
    compile_electricity_day_ahead_request,
)
from tsfm_lab.domains.electricity.data import (
    ElectricityDatasetManifest,
    build_electricity_dataset,
    delivery_day_period_counts,
    electricity_dataset_content_fingerprint,
    validate_electricity_dataset_revision,
    validate_electricity_time_grid,
)
from tsfm_lab.domains.electricity.decision import (
    ElectricityDayAheadDecision,
    SelectedFeatureSnapshot,
    electricity_snapshot_archive_fingerprint,
    select_latest_feature_snapshots,
    snapshot_selection_fingerprint,
)
from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    ElectricityMarketRegime,
    ElectricityMarketScope,
    day_ahead_decision_for_delivery_day,
    delivery_day_calendar,
    market_calendar,
    market_regime_for_delivery_day,
)
from tsfm_lab.domains.electricity.source import (
    ElectricitySourceAsset,
    source_ledger_fingerprint,
    source_ledger_from_payload,
    source_ledger_payload,
    validate_source_ledger,
)

__all__ = [
    "DE_LU_DAY_AHEAD_SCOPE",
    "ElectricityDatasetManifest",
    "ElectricityDayAheadCompilation",
    "ElectricityDayAheadDecision",
    "ElectricityMarketRegime",
    "ElectricityMarketScope",
    "ElectricitySourceAsset",
    "RawCaptureRecord",
    "SelectedFeatureSnapshot",
    "build_electricity_dataset",
    "compile_electricity_day_ahead_request",
    "day_ahead_decision_for_delivery_day",
    "delivery_day_calendar",
    "delivery_day_period_counts",
    "electricity_dataset_content_fingerprint",
    "electricity_snapshot_archive_fingerprint",
    "market_calendar",
    "market_regime_for_delivery_day",
    "raw_capture_record_from_dict",
    "record_raw_capture",
    "select_latest_feature_snapshots",
    "snapshot_selection_fingerprint",
    "source_ledger_fingerprint",
    "source_ledger_from_payload",
    "source_ledger_payload",
    "validate_electricity_dataset_revision",
    "validate_electricity_time_grid",
    "validate_source_ledger",
]
