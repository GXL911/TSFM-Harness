"""Small first-read facade for benchmark definition and governance.

Only the canonical benchmark / experiment / evidence workflow is exported via
``__all__``. Lower-level cells, statuses, comparison rows, protocol fingerprint
helpers, and verification-reference records remain available from their owning
submodules for advanced use and compatibility.
"""

from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentCell,
    ExperimentPlan,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
    rolling_origin_protocol_fingerprint,
    rolling_origin_protocol_payload,
)
from tsfm_lab.benchmark.dispatch import execute_plan_cell, forecast_job_from_plan_cell
from tsfm_lab.benchmark.governance import (
    AcceptancePolicy,
    AcceptanceReport,
    AcceptanceStatus,
    CellObservation,
    CellResolution,
    CellResolutionStatus,
    ComparisonMember,
    ComparisonSet,
    ExperimentEvidence,
    VerificationEvidenceRef,
    build_comparison_set,
    comparison_metric_rows,
    evaluate_acceptance,
    resolve_experiment_evidence,
)
from tsfm_lab.benchmark.store import FileBenchmarkStore

__all__ = [
    "AcceptancePolicy",
    "AcceptanceReport",
    "BenchmarkCaseSpec",
    "BenchmarkSpec",
    "ComparisonSet",
    "ExperimentEvidence",
    "ExperimentPlan",
    "ExperimentSpec",
    "FileBenchmarkStore",
    "SystemUnderTestSpec",
    "build_comparison_set",
    "evaluate_acceptance",
    "execute_plan_cell",
    "materialize_experiment_plan",
    "resolve_experiment_evidence",
]
