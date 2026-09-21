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
from tsfm_lab.domains.electricity.information import (
    AvailabilityEvidence,
    ElectricityFeatureInformationContract,
    FeatureTemporalRole,
    InformationProtocol,
    ModelVisibility,
    ProtocolAdmission,
    RelationToOrigin,
    VintageMode,
    information_contract_ledger_fingerprint,
    information_contract_ledger_payload,
    information_contracts_from_payload,
    validate_information_contracts,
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
from tsfm_lab.domains.electricity.smard import (
    SmardDayAheadPriceEvidence,
    normalize_smard_day_ahead_prices,
)
from tsfm_lab.domains.electricity.source import (
    ElectricitySourceAsset,
    source_ledger_fingerprint,
    source_ledger_from_payload,
    source_ledger_payload,
    validate_source_ledger,
)

__all__ = [
    "AvailabilityEvidence",
    "DE_LU_DAY_AHEAD_SCOPE",
    "ElectricityDatasetManifest",
    "ElectricityDayAheadCompilation",
    "ElectricityDayAheadDecision",
    "ElectricityFeatureInformationContract",
    "ElectricityMarketRegime",
    "ElectricityMarketScope",
    "ElectricitySourceAsset",
    "FeatureTemporalRole",
    "InformationProtocol",
    "ModelVisibility",
    "ProtocolAdmission",
    "RawCaptureRecord",
    "RelationToOrigin",
    "SelectedFeatureSnapshot",
    "SmardDayAheadPriceEvidence",
    "VintageMode",
    "build_electricity_dataset",
    "compile_electricity_day_ahead_request",
    "day_ahead_decision_for_delivery_day",
    "delivery_day_calendar",
    "delivery_day_period_counts",
    "electricity_dataset_content_fingerprint",
    "electricity_snapshot_archive_fingerprint",
    "information_contract_ledger_fingerprint",
    "information_contract_ledger_payload",
    "information_contracts_from_payload",
    "market_calendar",
    "market_regime_for_delivery_day",
    "normalize_smard_day_ahead_prices",
    "raw_capture_record_from_dict",
    "record_raw_capture",
    "select_latest_feature_snapshots",
    "snapshot_selection_fingerprint",
    "source_ledger_fingerprint",
    "source_ledger_from_payload",
    "source_ledger_payload",
    "validate_electricity_dataset_revision",
    "validate_electricity_time_grid",
    "validate_information_contracts",
    "validate_source_ledger",
]
