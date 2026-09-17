"""Canonical Evaluation OS plus a small compatibility surface.

Canonical evaluation flows through ``EvaluationRequest -> MetricRecord ->
EvaluationEvidence``. ``split_single_holdout`` and direct array metrics remain
available for legacy/synthetic diagnostics but do not define durable truth.
"""

from tsfm_lab.evaluation.aggregation import (
    AggregateRecord,
    AggregationMode,
    aggregate_metric_records,
)
from tsfm_lab.evaluation.artifacts import (
    forecast_artifact_sha256,
    forecast_result_artifact_bytes,
    forecast_result_from_artifact_bytes,
    forecast_result_to_artifact_dict,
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
    MetricFamily,
    MetricRecord,
    MetricStatus,
    ReductionKind,
)
from tsfm_lab.evaluation.split import split_single_holdout
from tsfm_lab.evaluation.store import FileEvaluationStore

__all__ = [
    "AggregateRecord",
    "AggregationMode",
    "EvaluationEvidence",
    "EvaluationPlan",
    "EvaluationRequest",
    "EvaluationTarget",
    "FileEvaluationStore",
    "MetricFamily",
    "MetricRecord",
    "MetricSpec",
    "MetricStatus",
    "ReductionKind",
    "aggregate_metric_records",
    "build_evaluation_evidence",
    "build_evaluation_request",
    "default_evaluation_plan",
    "evaluate_request",
    "forecast_artifact_sha256",
    "forecast_result_artifact_bytes",
    "forecast_result_from_artifact_bytes",
    "forecast_result_to_artifact_dict",
    "split_single_holdout",
]
