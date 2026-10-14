from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

FEV_SOURCE_REVISION = "81cf1255bb0c88dc039ae9bca23f73db6d9dfa61"
GIFT_EVAL_SOURCE_REVISION = "4d5ab3fa0fe7451bbf59bb1ff6dd76e6e414d64a"
GLUONTS_SOURCE_REVISION = "v0.15.1"

FEV_TASK_SOURCE = f"autogluon/fev@{FEV_SOURCE_REVISION}:src/fev/task.py"
FEV_METRICS_SOURCE = f"autogluon/fev@{FEV_SOURCE_REVISION}:src/fev/metrics.py"
GIFT_EVAL_README_SOURCE = (
    f"SalesforceAIResearch/gift-eval@{GIFT_EVAL_SOURCE_REVISION}:README.md"
)
GIFT_EVAL_PROJECT_SOURCE = (
    f"SalesforceAIResearch/gift-eval@{GIFT_EVAL_SOURCE_REVISION}:pyproject.toml"
)
GIFT_EVAL_DATA_SOURCE = (
    f"SalesforceAIResearch/gift-eval@{GIFT_EVAL_SOURCE_REVISION}:src/gift_eval/data.py"
)
GLUONTS_METRICS_SOURCE = (
    f"awslabs/gluonts@{GLUONTS_SOURCE_REVISION}:src/gluonts/ev/metrics.py"
)


class BridgeLimitationKind(str, Enum):
    """Root cause for an external benchmark semantic limitation."""

    CORE_REPRESENTABILITY_GAP = "R1"
    PROTOCOL_REPRESENTABILITY_GAP = "R2"
    METRIC_SEMANTIC_MISMATCH = "R3"
    BRIDGE_IMPLEMENTATION_DEBT = "R4"
    EXTERNAL_AMBIGUITY = "R5"


class BridgeAuditStatus(str, Enum):
    OPEN = "open"
    RESOLVED = "resolved"


@dataclass(frozen=True)
class BridgeSemanticAudit:
    """One source-pinned external semantic surface.

    These records classify limitations; they do not silently relax bridge
    admission. ``RESOLVED`` means repository source now contains the semantic
    representation or translation needed for this surface.
    """

    source: str
    surface: str
    kind: BridgeLimitationKind
    status: BridgeAuditStatus
    rationale: str
    evidence_refs: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("source must be a non-empty string.")
        if not isinstance(self.surface, str) or not self.surface.strip():
            raise ValueError("surface must be a non-empty string.")
        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("rationale must be a non-empty string.")
        if not isinstance(self.evidence_refs, tuple) or not self.evidence_refs:
            raise ValueError("evidence_refs must be a non-empty tuple.")
        if not all(isinstance(ref, str) and ref.strip() for ref in self.evidence_refs):
            raise TypeError("evidence_refs must contain non-empty strings.")
        object.__setattr__(self, "source", self.source.strip())
        object.__setattr__(self, "surface", self.surface.strip())
        object.__setattr__(self, "kind", BridgeLimitationKind(self.kind))
        object.__setattr__(self, "status", BridgeAuditStatus(self.status))
        object.__setattr__(self, "rationale", self.rationale.strip())
        object.__setattr__(
            self,
            "evidence_refs",
            tuple(ref.strip() for ref in self.evidence_refs),
        )

    @property
    def audit_id(self) -> str:
        return f"{self.source}:{self.surface}"

    def to_dict(self) -> dict[str, object]:
        return {
            "audit_id": self.audit_id,
            "source": self.source,
            "surface": self.surface,
            "kind": self.kind.value,
            "status": self.status.value,
            "rationale": self.rationale,
            "evidence_refs": list(self.evidence_refs),
        }


FEV_SEMANTIC_AUDIT = (
    BridgeSemanticAudit(
        source="fev",
        surface="point_only_quantile_contract",
        kind=BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT,
        status=BridgeAuditStatus.RESOLVED,
        rationale=(
            "FEV permits an empty quantile_levels list and materializes q_pred with Q=0; "
            "the harness core also supports empty task/request quantiles. The older bridge "
            "rejection was stale rather than a core limitation."
        ),
        evidence_refs=(FEV_TASK_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="generate_univariate_targets_from",
        kind=BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV can transform source columns into separate univariate item identities. "
            "The canonical core can represent the transformed result, but the current "
            "definition-only bridge does not materialize that dataset rewrite."
        ),
        evidence_refs=(FEV_TASK_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="context_length_range",
        kind=BridgeLimitationKind.PROTOCOL_REPRESENTABILITY_GAP,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV min/max context constraints describe a range plus per-item filtering and "
            "truncation; the current generic task/protocol seam admits either unbounded context "
            "or one fixed context length."
        ),
        evidence_refs=(FEV_TASK_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="timestamp_or_timedelta_rolling_geometry",
        kind=BridgeLimitationKind.PROTOCOL_REPRESENTABILITY_GAP,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV accepts timestamp cutoffs and offset-string window steps; the current generic "
            "RollingOriginProtocol is index-based."
        ),
        evidence_refs=(FEV_TASK_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="nondefault_negative_relative_cutoff",
        kind=BridgeLimitationKind.PROTOCOL_REPRESENTABILITY_GAP,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV interprets negative cutoffs relative to each series end, while the current "
            "generic protocol stores one absolute target-start index."
        ),
        evidence_refs=(FEV_TASK_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="window_macro_aggregation",
        kind=BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV computes a score for each evaluation window and then arithmetic-means the "
            "window scores. The harness aggregation layer can express macro aggregation, but "
            "BenchmarkCaseSpec/BridgedBenchmarkCase does not currently bind that external "
            "aggregation requirement into the translated case."
        ),
        evidence_refs=(FEV_TASK_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="multivariate_rmse",
        kind=BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV computes RMSE independently per target dimension after reducing item/horizon "
            "axes and then averages the per-target roots; the internal RMSE uses one global "
            "root-mean sufficient-statistics reduction."
        ),
        evidence_refs=(FEV_TASK_SOURCE, FEV_METRICS_SOURCE),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="mase_undefined_scale_handling",
        kind=BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV represents undefined seasonal scales as non-finite per-item values and excludes "
            "them with a safe mean; the internal evaluator emits explicit NOT_APPLICABLE evidence "
            "when a request cannot produce a valid scale."
        ),
        evidence_refs=(FEV_METRICS_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="wql_target_reduction_and_degenerate_denominator",
        kind=BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "FEV normalizes WQL per target dimension and then averages dimensions, while the "
            "internal metric owns global additive numerator/denominator statistics; zero-target "
            "denominator handling also differs."
        ),
        evidence_refs=(FEV_TASK_SOURCE, FEV_METRICS_SOURCE),
    ),
    BridgeSemanticAudit(
        source="fev",
        surface="unmapped_metric_or_metric_parameters",
        kind=BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "An external metric name or parameter set is not exact merely because a similarly "
            "named internal metric exists; reduction and edge-case semantics require source proof."
        ),
        evidence_refs=(FEV_METRICS_SOURCE,),
    ),
)


GIFT_EVAL_SEMANTIC_AUDIT = (
    BridgeSemanticAudit(
        source="gift-eval",
        surface="multivariate_array_dimension_materialization",
        kind=BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "GIFT-Eval stores a multivariate target as an ordered array axis and exposes its "
            "dimension count. Deterministic positional canonical identities are possible, but "
            "the current definition-only bridge does not materialize the array dimensions into "
            "canonical target columns and therefore requires explicit names."
        ),
        evidence_refs=(GIFT_EVAL_DATA_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="gift-eval",
        surface="past_dynamic_array_dimension_materialization",
        kind=BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "GIFT-Eval stores past dynamic features as an ordered array axis and exposes the "
            "dimension count. The current bridge does not materialize deterministic positional "
            "canonical feature identities and therefore requires explicit names."
        ),
        evidence_refs=(GIFT_EVAL_DATA_SOURCE,),
    ),
    BridgeSemanticAudit(
        source="gift-eval",
        surface="full_leaderboard_point_forecast_source",
        kind=BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "GIFT-Eval point metrics explicitly bind either the mean forecast or q=0.5. The "
            "current generic point metric evaluators consume ForecastResult.point without an "
            "external forecast-source selector."
        ),
        evidence_refs=(
            GIFT_EVAL_PROJECT_SOURCE,
            GIFT_EVAL_README_SOURCE,
            GLUONTS_METRICS_SOURCE,
        ),
    ),
    BridgeSemanticAudit(
        source="gift-eval",
        surface="full_leaderboard_metric_family",
        kind=BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "The full result schema includes MSE, MAPE, sMAPE, MSIS, NRMSE and ND semantics that "
            "are not all represented by the current canonical metric engine."
        ),
        evidence_refs=(GIFT_EVAL_PROJECT_SOURCE, GLUONTS_METRICS_SOURCE),
    ),
    BridgeSemanticAudit(
        source="gift-eval",
        surface="wql_request_local_zero_denominator",
        kind=BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "GIFT-Eval evaluates GluonTS MeanWeightedSumQuantileLoss with axis=None, so one "
            "global positive denominator can absorb series whose local horizon target sum is "
            "zero. The internal evaluator emits NOT_APPLICABLE before aggregation for any request "
            "whose local absolute-target sum is zero. The finite positive-local-denominator path "
            "has the same global sufficient-statistics formula; this edge state does not."
        ),
        evidence_refs=(GIFT_EVAL_README_SOURCE, GLUONTS_METRICS_SOURCE),
    ),
    BridgeSemanticAudit(
        source="gift-eval",
        surface="nonstandard_wql_profile_scope",
        kind=BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT,
        status=BridgeAuditStatus.OPEN,
        rationale=(
            "The metric formula can represent other quantile grids, but the current bridge is "
            "deliberately scoped to GIFT-Eval's audited standard 0.1..0.9 profile. A separate "
            "variant/profile translation would be required rather than silently changing the "
            "benchmark identity."
        ),
        evidence_refs=(GIFT_EVAL_README_SOURCE, GLUONTS_METRICS_SOURCE),
    ),
)


EXTERNAL_BRIDGE_SEMANTIC_AUDIT = FEV_SEMANTIC_AUDIT + GIFT_EVAL_SEMANTIC_AUDIT


def semantic_audit_for(source: str, surface: str) -> BridgeSemanticAudit:
    key = (source.strip(), surface.strip())
    matches = [
        item
        for item in EXTERNAL_BRIDGE_SEMANTIC_AUDIT
        if (item.source, item.surface) == key
    ]
    if len(matches) != 1:
        raise KeyError(f"no unique external bridge semantic audit for {key!r}.")
    return matches[0]
