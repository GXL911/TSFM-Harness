from __future__ import annotations

import ast
from pathlib import Path

import pytest

import tsfm_lab.bridges as bridges
from tsfm_lab.bridges import (
    BridgeCompatibilityError,
    BridgeProvenance,
    bridge_fev_task,
    bridge_gift_eval_wql_case,
    build_gift_eval_submission_config,
    validate_gift_eval_result_rows,
)
from tsfm_lab.bridges.gift_eval import GIFT_EVAL_RESULT_COLUMNS

EXPECTED_BRIDGE_PUBLIC_SURFACE = [
    "BridgeCompatibilityError",
    "BridgeProvenance",
    "BridgedBenchmarkCase",
    "bridge_fev_task",
    "bridge_gift_eval_wql_case",
    "build_gift_eval_submission_config",
    "validate_gift_eval_result_rows",
]


def _fev_task(**overrides):
    raw = {
        "dataset_path": "autogluon/chronos_datasets",
        "dataset_config": "m4_hourly",
        "dataset_fingerprint": "19e36bb78b718d8d",
        "horizon": 24,
        "num_windows": 2,
        "initial_cutoff": None,
        "window_step_size": 24,
        "min_context_length": 1,
        "max_context_length": None,
        "seasonality": 24,
        "eval_metric": "MAE",
        "extra_metrics": ["RMSE"],
        "quantile_levels": [0.1, 0.5, 0.9],
        "id_column": "id",
        "timestamp_column": "timestamp",
        "target": "target",
        "known_dynamic_columns": ["known"],
        "past_dynamic_columns": ["observed"],
        "static_columns": ["region"],
        "task_name": "m4_hourly",
        "fev_version": "0.6.0",
    }
    raw.update(overrides)
    return raw


def _gift_case(**overrides):
    raw = {
        "name": "electricity",
        "freq": "15T",
        "term": "short",
        "prediction_length": 48,
        "windows": 3,
        "target_dim": 1,
        "seasonality": 96,
        "data_revision": "salesforce-gifteval-2026-09",
        "domain": "Energy",
        "gift_eval_version": "snapshot-2026-09",
    }
    raw.update(overrides)
    return raw


def test_bridge_public_surface_is_small_and_explicit():
    assert bridges.__all__ == EXPECTED_BRIDGE_PUBLIC_SURFACE


def test_bridge_provenance_is_deterministic_but_separate_from_case_identity():
    first = BridgeProvenance.from_payload(
        source="fev",
        source_version="1",
        external_id="task-a",
        payload={"b": 2, "a": 1},
    )
    second = BridgeProvenance.from_payload(
        source="fev",
        source_version="1",
        external_id="task-a",
        payload={"a": 1, "b": 2},
    )
    changed_version = BridgeProvenance.from_payload(
        source="fev",
        source_version="2",
        external_id="task-a",
        payload={"a": 1, "b": 2},
    )

    assert first.source_payload_json == second.source_payload_json
    assert first.fingerprint() == second.fingerprint()
    assert changed_version.fingerprint() != first.fingerprint()


def test_fev_exact_task_translation_preserves_roles_protocol_and_metrics():
    bridged = bridge_fev_task(_fev_task())
    case = bridged.case

    assert case.case_id == "fev:m4_hourly"
    assert case.task.dataset.dataset_id == "fev:autogluon/chronos_datasets:m4_hourly"
    assert case.task.dataset.data_revision == "fev:19e36bb78b718d8d"
    assert case.task.dataset.target_columns == ("target",)
    assert case.task.dataset.past_covariates == ("observed",)
    assert case.task.dataset.future_covariates == ("known",)
    assert case.task.dataset.static_features == ("region",)
    assert case.protocol.stride == 24
    assert case.protocol.num_origins == 2
    assert case.protocol.first_target_start_index is None
    assert [metric.name for metric in case.evaluation_plan.metrics] == ["mae", "rmse"]
    assert bridged.provenance.source == "fev"
    assert bridged.provenance.source_version == "0.6.0"


def test_fev_provenance_only_changes_do_not_change_canonical_case_identity():
    base = bridge_fev_task(_fev_task())
    changed_version = bridge_fev_task(_fev_task(fev_version="0.7.0"))
    changed_seasonality = bridge_fev_task(_fev_task(seasonality=168))

    assert base.case.fingerprint() == changed_version.case.fingerprint()
    assert base.provenance.fingerprint() != changed_version.provenance.fingerprint()
    assert base.case.fingerprint() == changed_seasonality.case.fingerprint()
    assert base.provenance.fingerprint() != changed_seasonality.provenance.fingerprint()


def test_fev_semantic_changes_change_canonical_case_identity():
    base = bridge_fev_task(_fev_task())
    changed_revision = bridge_fev_task(_fev_task(dataset_fingerprint="new-revision"))
    changed_horizon = bridge_fev_task(
        _fev_task(horizon=12, window_step_size=12)
    )
    changed_protocol = bridge_fev_task(_fev_task(window_step_size=12))
    changed_metric = bridge_fev_task(_fev_task(extra_metrics=[]))

    base_fingerprint = base.case.fingerprint()
    assert changed_revision.case.fingerprint() != base_fingerprint
    assert changed_horizon.case.fingerprint() != base_fingerprint
    assert changed_protocol.case.fingerprint() != base_fingerprint
    assert changed_metric.case.fingerprint() != base_fingerprint


def test_fev_default_relative_cutoff_maps_to_latest_anchored_protocol():
    # -horizon - (num_windows - 1) * step = -24 - 24 = -48
    bridged = bridge_fev_task(_fev_task(initial_cutoff=-48))
    assert bridged.case.protocol.first_target_start_index is None
    assert bridged.case.protocol.num_origins == 2


def test_fev_point_only_task_translates_without_inventing_quantiles():
    bridged = bridge_fev_task(_fev_task(quantile_levels=None, extra_metrics=[]))
    assert bridged.case.task.quantiles == ()
    assert [metric.name for metric in bridged.case.evaluation_plan.metrics] == ["mae"]
    assert bridged.provenance.source_payload["quantile_levels"] == []


def test_fev_timestamp_cutoff_fails_closed():
    with pytest.raises(BridgeCompatibilityError, match="timestamp-string"):
        bridge_fev_task(_fev_task(initial_cutoff="2024-01-01"))


def test_fev_context_range_fails_closed_when_not_exactly_representable():
    with pytest.raises(BridgeCompatibilityError, match="min/max context range"):
        bridge_fev_task(_fev_task(min_context_length=4, max_context_length=32))


def test_fev_mase_is_rejected_until_undefined_scale_semantics_match():
    with pytest.raises(BridgeCompatibilityError, match="undefined/zero seasonal-scale"):
        bridge_fev_task(_fev_task(eval_metric="MASE", extra_metrics=[]))


def test_fev_wql_is_rejected_until_reduction_semantics_match():
    with pytest.raises(BridgeCompatibilityError, match="per-target"):
        bridge_fev_task(_fev_task(eval_metric="WQL", extra_metrics=[]))


def test_fev_multivariate_rmse_is_rejected_due_reduction_difference():
    with pytest.raises(BridgeCompatibilityError, match="multivariate RMSE"):
        bridge_fev_task(
            _fev_task(target=["a", "b"], eval_metric="RMSE", extra_metrics=[])
        )


def test_gift_eval_wql_case_maps_dataset_protocol_and_exact_metric_profile():
    bridged = bridge_gift_eval_wql_case(_gift_case())
    case = bridged.case

    assert case.case_id == "gift-eval:electricity/15T/short"
    assert case.task.horizon == 48
    assert case.task.dataset.frequency == "15T"
    assert case.task.dataset.target_columns == ("target",)
    assert case.protocol.stride == 48
    assert case.protocol.num_origins == 3
    assert [metric.name for metric in case.evaluation_plan.metrics] == [
        "mean_weighted_quantile_loss"
    ]
    assert bridged.provenance.source_payload["evaluation_profile"] == "exact-wql"
    assert bridged.provenance.source_payload["full_submission_metric_coverage"] is False


def test_gift_eval_provenance_only_changes_do_not_change_case_identity():
    base = bridge_gift_eval_wql_case(_gift_case())
    changed_version = bridge_gift_eval_wql_case(
        _gift_case(gift_eval_version="snapshot-next")
    )
    changed_seasonality = bridge_gift_eval_wql_case(_gift_case(seasonality=24))

    assert base.case.fingerprint() == changed_version.case.fingerprint()
    assert base.provenance.fingerprint() != changed_version.provenance.fingerprint()
    assert base.case.fingerprint() == changed_seasonality.case.fingerprint()
    assert base.provenance.fingerprint() != changed_seasonality.provenance.fingerprint()


def test_gift_eval_semantic_changes_change_case_identity():
    base = bridge_gift_eval_wql_case(_gift_case())
    changed_revision = bridge_gift_eval_wql_case(_gift_case(data_revision="next"))
    changed_windows = bridge_gift_eval_wql_case(_gift_case(windows=4))
    changed_term = bridge_gift_eval_wql_case(_gift_case(term="medium"))

    base_fingerprint = base.case.fingerprint()
    assert changed_revision.case.fingerprint() != base_fingerprint
    assert changed_windows.case.fingerprint() != base_fingerprint
    assert changed_term.case.fingerprint() != base_fingerprint


def test_gift_eval_multivariate_targets_require_stable_explicit_names():
    with pytest.raises(BridgeCompatibilityError, match="explicit stable target_columns"):
        bridge_gift_eval_wql_case(_gift_case(target_dim=3))

    bridged = bridge_gift_eval_wql_case(
        _gift_case(target_dim=3, target_columns=["load", "price", "temperature"])
    )
    assert bridged.case.task.dataset.target_columns == (
        "load",
        "price",
        "temperature",
    )


def test_gift_eval_past_covariates_require_stable_explicit_names():
    with pytest.raises(BridgeCompatibilityError, match="explicit stable column names"):
        bridge_gift_eval_wql_case(_gift_case(past_feat_dynamic_real_dim=2))


def test_gift_eval_zero_shot_submission_metadata_is_fail_closed():
    with pytest.raises(BridgeCompatibilityError, match="no test-data leakage"):
        build_gift_eval_submission_config(
            model="candidate",
            model_type="zero-shot",
            model_dtype="float32",
            model_link="https://example.com/model",
            code_link="https://example.com/code",
            org="example",
            testdata_leakage="Yes",
            replication_code_available="Yes",
            used_gift_eval_training_data=False,
        )

    with pytest.raises(BridgeCompatibilityError, match="explicit declaration"):
        build_gift_eval_submission_config(
            model="candidate",
            model_type="zero-shot",
            model_dtype="float32",
            model_link="https://example.com/model",
            code_link="https://example.com/code",
            org="example",
            testdata_leakage="No",
            replication_code_available="Yes",
            used_gift_eval_training_data=None,
        )

    config = build_gift_eval_submission_config(
        model="candidate",
        model_type="zero-shot",
        model_dtype="bfloat16",
        model_link="https://example.com/model",
        code_link="https://example.com/code",
        org="example",
        testdata_leakage="No",
        replication_code_available="Yes",
        used_gift_eval_training_data=False,
    )
    assert config["model_type"] == "zero-shot"
    assert config["testdata_leakage"] == "No"


def _gift_result_row(dataset: str = "electricity/15T/short") -> dict[str, object]:
    row: dict[str, object] = {
        "dataset": dataset,
        "model": "candidate",
        "domain": "Energy",
        "num_variates": 1,
    }
    for column in GIFT_EVAL_RESULT_COLUMNS[2:-2]:
        row[column] = 1.0
    return row


def test_gift_eval_external_result_validator_checks_schema_count_and_duplicates():
    normalized = validate_gift_eval_result_rows(
        [_gift_result_row()],
        expected_config_count=1,
    )
    assert len(normalized) == 1
    assert set(normalized[0]) == set(GIFT_EVAL_RESULT_COLUMNS)

    with pytest.raises(BridgeCompatibilityError, match="duplicate"):
        validate_gift_eval_result_rows([_gift_result_row(), _gift_result_row()])

    with pytest.raises(BridgeCompatibilityError, match="row count mismatch"):
        validate_gift_eval_result_rows(
            [_gift_result_row()], expected_config_count=2
        )


def test_bridge_package_does_not_depend_on_external_runtime_packages_or_execution():
    root = Path(__file__).resolve().parents[1] / "src" / "tsfm_lab" / "bridges"
    forbidden_prefixes = (
        "fev",
        "gift_eval",
        "gluonts",
        "datasets",
        "tsfm_lab.execution",
        "tsfm_lab.runtime",
    )

    for path in root.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_modules: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                imported_modules.append(node.module)
        offenders = [
            module
            for module in imported_modules
            if any(
                module == prefix or module.startswith(prefix + ".")
                for prefix in forbidden_prefixes
            )
        ]
        assert not offenders, (
            f"{path.name} imports forbidden bridge dependencies: {offenders}"
        )
