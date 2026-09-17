"""Small first-read facade for canonical evaluation workflows.

Canonical evaluation flows through ``EvaluationRequest -> MetricRecord ->
EvaluationEvidence``. Package-level exports intentionally expose only request,
plan, evidence, persistence, and evaluation workflow objects. Record internals,
aggregation machinery, forecast codecs, and legacy array helpers remain as
compatibility attributes and in their owning submodules.
"""

from tsfm_lab.evaluation.aggregation import (
    AggregateRecord as AggregateRecord,
    AggregationMode as AggregationMode,
    aggregate_metric_records as aggregate_metric_records,
)
from tsfm_lab.evaluation.artifacts import (
    forecast_artifact_sha256 as forecast_artifact_sha256,
    forecast_result_artifact_bytes as forecast_result_artifact_bytes,
    forecast_result_from_artifact_bytes as forecast_result_from_artifact_bytes,
    forecast_result_to_artifact_dict as forecast_result_to_artifact_dict,
)
from tsfm_lab.evaluation.contracts import (
    EvaluationRequest,
    EvaluationTarget,
    build_evaluation_request,
)
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.evidence import (
    EvaluationEvidence,
    build_evaluation_evidence,
)
from tsfm_lab.evaluation.plan import (
    EvaluationPlan,
    MetricSpec,
    default_evaluation_plan,
)
from tsfm_lab.evaluation.records import (
    MetricFamily as MetricFamily,
    MetricRecord as MetricRecord,
    MetricStatus as MetricStatus,
    ReductionKind as ReductionKind,
)
from tsfm_lab.evaluation.split import split_single_holdout as split_single_holdout
from tsfm_lab.evaluation.store import FileEvaluationStore

__all__ = [
    "EvaluationEvidence",
    "EvaluationPlan",
    "EvaluationRequest",
    "EvaluationTarget",
    "FileEvaluationStore",
    "MetricSpec",
    "build_evaluation_evidence",
    "build_evaluation_request",
    "default_evaluation_plan",
    "evaluate_request",
]
