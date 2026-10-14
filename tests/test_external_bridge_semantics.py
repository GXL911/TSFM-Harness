from __future__ import annotations

import pytest

from tsfm_lab.bridges import (
    BridgeCompatibilityError,
    bridge_fev_task,
    bridge_gift_eval_wql_case,
)
from tsfm_lab.bridges.semantic_audit import (
    EXTERNAL_BRIDGE_SEMANTIC_AUDIT,
    BridgeAuditStatus,
    BridgeLimitationKind,
    semantic_audit_for,
)


def _fev_raw(**overrides):
    raw = {
        "dataset_path": "local/example.parquet",
        "dataset_fingerprint": "fixture-fingerprint",
        "horizon": 3,
        "num_windows": 1,
        "eval_metric": "MAE",
        "target": "target",
    }
    raw.update(overrides)
    return raw


def _gift_raw(**overrides):
    raw = {
        "name": "example",
        "freq": "h",
        "term": "short",
        "prediction_length": 3,
        "windows": 2,
        "target_dim": 1,
        "data_revision": "fixture-revision",
    }
    raw.update(overrides)
    return raw


@pytest.mark.parametrize("quantile_levels", [None, []])
def test_fev_point_only_task_is_exactly_representable(quantile_levels):
    raw = _fev_raw()
    if quantile_levels is not None:
        raw["quantile_levels"] = quantile_levels

    bridged = bridge_fev_task(raw)

    assert bridged.case.task.quantiles == ()
    assert tuple(metric.name for metric in bridged.case.evaluation_plan.metrics) == ("mae",)
    assert bridged.provenance.source_payload["quantile_levels"] == []

    audit = semantic_audit_for("fev", "point_only_quantile_contract")
    assert audit.kind is BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT
    assert audit.status is BridgeAuditStatus.RESOLVED


def test_external_bridge_semantic_audit_has_unique_stable_source_pinned_ids():
    audit_ids = [item.audit_id for item in EXTERNAL_BRIDGE_SEMANTIC_AUDIT]
    assert len(audit_ids) == len(set(audit_ids))
    assert {item.kind for item in EXTERNAL_BRIDGE_SEMANTIC_AUDIT} <= set(
        BridgeLimitationKind
    )
    assert all(item.evidence_refs for item in EXTERNAL_BRIDGE_SEMANTIC_AUDIT)
    assert all(
        "@" in evidence_ref and ":" in evidence_ref
        for item in EXTERNAL_BRIDGE_SEMANTIC_AUDIT
        for evidence_ref in item.evidence_refs
    )


def test_current_audited_external_set_has_no_proven_open_core_or_ambiguity_gap():
    open_r1_r5 = [
        item.audit_id
        for item in EXTERNAL_BRIDGE_SEMANTIC_AUDIT
        if item.kind
        in {
            BridgeLimitationKind.CORE_REPRESENTABILITY_GAP,
            BridgeLimitationKind.EXTERNAL_AMBIGUITY,
        }
        and item.status is BridgeAuditStatus.OPEN
    ]
    assert open_r1_r5 == []


def test_fev_window_score_aggregation_is_bridge_debt_not_metric_kernel_gap():
    audit = semantic_audit_for("fev", "window_macro_aggregation")
    assert audit.kind is BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT
    assert audit.status is BridgeAuditStatus.OPEN


def test_fev_multivariate_rmse_remains_metric_semantic_mismatch():
    with pytest.raises(BridgeCompatibilityError, match="multivariate RMSE"):
        bridge_fev_task(_fev_raw(target=["a", "b"], eval_metric="RMSE"))

    audit = semantic_audit_for("fev", "multivariate_rmse")
    assert audit.kind is BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH
    assert audit.status is BridgeAuditStatus.OPEN


def test_fev_mase_remains_metric_semantic_mismatch():
    with pytest.raises(BridgeCompatibilityError, match="FEV MASE is not mapped"):
        bridge_fev_task(_fev_raw(eval_metric="MASE"))

    audit = semantic_audit_for("fev", "mase_undefined_scale_handling")
    assert audit.kind is BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH
    assert audit.status is BridgeAuditStatus.OPEN


def test_fev_wql_remains_metric_semantic_mismatch_not_core_gap():
    with pytest.raises(BridgeCompatibilityError, match="FEV WQL is not mapped"):
        bridge_fev_task(
            _fev_raw(eval_metric="WQL", quantile_levels=[0.1, 0.5, 0.9])
        )

    audit = semantic_audit_for(
        "fev", "wql_target_reduction_and_degenerate_denominator"
    )
    assert audit.kind is BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH
    assert audit.status is BridgeAuditStatus.OPEN


def test_fev_context_range_is_protocol_gap():
    with pytest.raises(BridgeCompatibilityError, match="min/max context range"):
        bridge_fev_task(_fev_raw(min_context_length=2, max_context_length=8))

    audit = semantic_audit_for("fev", "context_length_range")
    assert audit.kind is BridgeLimitationKind.PROTOCOL_REPRESENTABILITY_GAP
    assert audit.status is BridgeAuditStatus.OPEN


def test_fev_timestamp_geometry_is_protocol_gap():
    with pytest.raises(BridgeCompatibilityError, match="timestamp-string initial_cutoff"):
        bridge_fev_task(_fev_raw(initial_cutoff="2026-01-01"))

    audit = semantic_audit_for("fev", "timestamp_or_timedelta_rolling_geometry")
    assert audit.kind is BridgeLimitationKind.PROTOCOL_REPRESENTABILITY_GAP
    assert audit.status is BridgeAuditStatus.OPEN


def test_fev_nondefault_negative_relative_cutoff_is_protocol_gap():
    with pytest.raises(BridgeCompatibilityError, match="non-default negative initial_cutoff"):
        bridge_fev_task(_fev_raw(initial_cutoff=-9, num_windows=1, horizon=3))

    audit = semantic_audit_for("fev", "nondefault_negative_relative_cutoff")
    assert audit.kind is BridgeLimitationKind.PROTOCOL_REPRESENTABILITY_GAP
    assert audit.status is BridgeAuditStatus.OPEN


def test_fev_generated_univariate_targets_are_bridge_debt_not_core_gap():
    with pytest.raises(BridgeCompatibilityError, match="generate_univariate_targets_from"):
        bridge_fev_task(
            _fev_raw(generate_univariate_targets_from=["load", "temperature"])
        )

    audit = semantic_audit_for("fev", "generate_univariate_targets_from")
    assert audit.kind is BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT
    assert audit.status is BridgeAuditStatus.OPEN


def test_gift_standard_wql_profile_remains_narrowly_representable():
    bridged = bridge_gift_eval_wql_case(_gift_raw())

    expected_quantiles = tuple(round(index / 10, 1) for index in range(1, 10))
    assert bridged.case.task.quantiles == expected_quantiles
    assert tuple(metric.name for metric in bridged.case.evaluation_plan.metrics) == (
        "mean_weighted_quantile_loss",
    )
    assert bridged.provenance.source_payload["full_submission_metric_coverage"] is False


def test_gift_full_point_metric_profile_is_metric_semantic_mismatch():
    audit = semantic_audit_for("gift-eval", "full_leaderboard_point_forecast_source")
    assert audit.kind is BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH
    assert audit.status is BridgeAuditStatus.OPEN


def test_gift_wql_zero_local_denominator_is_explicit_open_edge_case():
    audit = semantic_audit_for("gift-eval", "wql_request_local_zero_denominator")
    assert audit.kind is BridgeLimitationKind.METRIC_SEMANTIC_MISMATCH
    assert audit.status is BridgeAuditStatus.OPEN


def test_gift_multivariate_array_materialization_is_bridge_debt():
    with pytest.raises(BridgeCompatibilityError, match="target_dim alone is insufficient"):
        bridge_gift_eval_wql_case(_gift_raw(target_dim=2))

    audit = semantic_audit_for(
        "gift-eval", "multivariate_array_dimension_materialization"
    )
    assert audit.kind is BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT
    assert audit.status is BridgeAuditStatus.OPEN


def test_gift_past_dynamic_array_materialization_is_bridge_debt():
    with pytest.raises(BridgeCompatibilityError, match="explicit stable column names"):
        bridge_gift_eval_wql_case(_gift_raw(past_feat_dynamic_real_dim=2))

    audit = semantic_audit_for(
        "gift-eval", "past_dynamic_array_dimension_materialization"
    )
    assert audit.kind is BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT
    assert audit.status is BridgeAuditStatus.OPEN


def test_gift_nonstandard_wql_grid_fails_closed_as_profile_scope():
    with pytest.raises(BridgeCompatibilityError, match="quantiles 0.1 through 0.9"):
        bridge_gift_eval_wql_case(_gift_raw(quantile_levels=[0.1, 0.5, 0.9]))

    audit = semantic_audit_for("gift-eval", "nonstandard_wql_profile_scope")
    assert audit.kind is BridgeLimitationKind.BRIDGE_IMPLEMENTATION_DEBT
    assert audit.status is BridgeAuditStatus.OPEN
