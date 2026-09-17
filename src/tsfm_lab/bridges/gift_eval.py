from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from tsfm_lab.benchmark.control import BenchmarkCaseSpec
from tsfm_lab.bridges.contracts import (
    BridgeCompatibilityError,
    BridgeProvenance,
    BridgedBenchmarkCase,
)
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.spec import ForecastTaskSpec

GIFT_EVAL_STANDARD_QUANTILES = tuple(round(index / 10, 1) for index in range(1, 10))
GIFT_EVAL_MODEL_TYPES = (
    "statistical",
    "deep-learning",
    "agentic",
    "pretrained",
    "fine-tuned",
    "zero-shot",
)
GIFT_EVAL_RESULT_COLUMNS = (
    "dataset",
    "model",
    "eval_metrics/MSE[mean]",
    "eval_metrics/MSE[0.5]",
    "eval_metrics/MAE[0.5]",
    "eval_metrics/MASE[0.5]",
    "eval_metrics/MAPE[0.5]",
    "eval_metrics/sMAPE[0.5]",
    "eval_metrics/MSIS",
    "eval_metrics/RMSE[mean]",
    "eval_metrics/NRMSE[mean]",
    "eval_metrics/ND[0.5]",
    "eval_metrics/mean_weighted_sum_quantile_loss",
    "domain",
    "num_variates",
)
_GIFT_METRIC_COLUMNS = GIFT_EVAL_RESULT_COLUMNS[2:-2]


def _required_string(value: Any, *, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BridgeCompatibilityError(
            f"GIFT-Eval {label} must be a non-empty string."
        )
    return value.strip()


def _optional_string(value: Any, *, label: str) -> str | None:
    if value is None:
        return None
    return _required_string(value, label=label)


def _positive_int(value: Any, *, label: str) -> int:
    if type(value) is not int or value < 1:
        raise BridgeCompatibilityError(
            f"GIFT-Eval {label} must be a positive integer."
        )
    return value


def _name_tuple(value: Any, *, label: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        values = (value,)
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        values = tuple(value)
    else:
        raise BridgeCompatibilityError(
            f"GIFT-Eval {label} must be a string or sequence of strings."
        )
    normalized = tuple(_required_string(item, label=label) for item in values)
    if len(set(normalized)) != len(normalized):
        raise BridgeCompatibilityError(
            f"GIFT-Eval {label} must not contain duplicates."
        )
    return normalized


def bridge_gift_eval_wql_case(raw: Mapping[str, Any]) -> BridgedBenchmarkCase:
    """Translate a normalized GIFT-Eval dataset config into an exact WQL case.

    This bridge intentionally does not claim full 15-column leaderboard metric
    compatibility. The exact internal evaluation profile contains only
    MeanWeightedSumQuantileLoss, whose current GluonTS/GIFT-Eval global-sum
    reduction matches the internal sufficient-statistics WQL reduction.
    """

    if not isinstance(raw, Mapping):
        raise TypeError("raw must be a mapping containing GIFT-Eval dataset metadata.")

    name = _required_string(raw.get("name"), label="name")
    frequency = _required_string(
        raw.get("freq", raw.get("frequency")), label="frequency"
    )
    term = _required_string(raw.get("term"), label="term").lower()
    if term not in {"short", "medium", "long"}:
        raise BridgeCompatibilityError(
            "GIFT-Eval term must be short, medium, or long."
        )
    prediction_length = _positive_int(
        raw.get("prediction_length"), label="prediction_length"
    )
    windows = _positive_int(raw.get("windows"), label="windows")
    target_dim = _positive_int(raw.get("target_dim"), label="target_dim")
    data_revision = _required_string(raw.get("data_revision"), label="data_revision")

    seasonality_raw = raw.get("seasonality")
    seasonality = (
        None
        if seasonality_raw is None
        else _positive_int(seasonality_raw, label="seasonality")
    )

    target_columns = _name_tuple(raw.get("target_columns"), label="target_columns")
    if target_columns:
        if len(target_columns) != target_dim:
            raise BridgeCompatibilityError(
                "GIFT-Eval len(target_columns) must exactly match target_dim."
            )
    elif target_dim == 1:
        target_columns = ("target",)
    else:
        raise BridgeCompatibilityError(
            "GIFT-Eval multivariate configs require explicit stable target_columns; "
            "target_dim alone is insufficient for canonical feature identity."
        )

    past_dynamic = _name_tuple(
        raw.get("past_dynamic_columns"), label="past_dynamic_columns"
    )
    past_dynamic_dim_raw = raw.get("past_feat_dynamic_real_dim", len(past_dynamic))
    if type(past_dynamic_dim_raw) is not int or past_dynamic_dim_raw < 0:
        raise BridgeCompatibilityError(
            "GIFT-Eval past_feat_dynamic_real_dim must be a non-negative integer."
        )
    if past_dynamic_dim_raw != len(past_dynamic):
        if past_dynamic_dim_raw > 0 and not past_dynamic:
            raise BridgeCompatibilityError(
                "GIFT-Eval past dynamic covariates require explicit stable column names; "
                "a dimension count alone is insufficient for canonical feature identity."
            )
        raise BridgeCompatibilityError(
            "GIFT-Eval past dynamic column names do not match "
            "past_feat_dynamic_real_dim."
        )

    quantile_raw = raw.get("quantile_levels", GIFT_EVAL_STANDARD_QUANTILES)
    quantiles = tuple(float(value) for value in quantile_raw)
    if quantiles != GIFT_EVAL_STANDARD_QUANTILES:
        raise BridgeCompatibilityError(
            "GIFT-Eval exact WQL profile requires quantiles 0.1 through 0.9 "
            "at 0.1 increments."
        )

    dataset_config = f"{name}/{frequency}/{term}"
    dataset = DatasetSpec(
        dataset_id=f"gift-eval:{dataset_config}",
        target_columns=target_columns,
        past_covariates=past_dynamic,
        frequency=frequency,
        series_id_columns=("item_id",),
        data_revision=f"gift-eval:{data_revision}",
    )
    task = ForecastTaskSpec(
        task_id=f"gift-eval:{dataset_config}",
        dataset=dataset,
        horizon=prediction_length,
        quantiles=quantiles,
    )
    protocol = RollingOriginProtocol(stride=prediction_length, num_origins=windows)
    evaluation_plan = EvaluationPlan(
        metrics=(MetricSpec.from_dict("mean_weighted_quantile_loss"),),
        plan_name="gift-eval-exact-wql",
    )
    case = BenchmarkCaseSpec(
        case_id=f"gift-eval:{dataset_config}",
        task=task,
        protocol=protocol,
        evaluation_plan=evaluation_plan,
        tags=("external:gift-eval", f"term:{term}", "profile:exact-wql"),
    )

    provenance_payload = {
        "name": name,
        "frequency": frequency,
        "term": term,
        "prediction_length": prediction_length,
        "windows": windows,
        "target_dim": target_dim,
        "target_columns": list(target_columns),
        "past_dynamic_columns": list(past_dynamic),
        "past_feat_dynamic_real_dim": past_dynamic_dim_raw,
        "seasonality": seasonality,
        "data_revision": data_revision,
        "quantile_levels": list(quantiles),
        "domain": _optional_string(raw.get("domain"), label="domain"),
        "evaluation_profile": "exact-wql",
        "full_submission_metric_coverage": False,
        "unsupported_leaderboard_metric_reason": (
            "GIFT-Eval point metrics bind named forecast types such as q=0.5 or mean; "
            "the current generic internal point metric contract does not encode that "
            "external forecast-type selection."
        ),
    }
    provenance = BridgeProvenance.from_payload(
        source="gift-eval",
        source_version=_optional_string(
            raw.get("gift_eval_version"), label="gift_eval_version"
        ),
        external_id=dataset_config,
        payload=provenance_payload,
    )
    return BridgedBenchmarkCase(case=case, provenance=provenance)


def build_gift_eval_submission_config(
    *,
    model: str,
    model_type: str,
    model_dtype: str,
    model_link: str,
    code_link: str,
    org: str,
    testdata_leakage: str,
    replication_code_available: str,
    used_gift_eval_training_data: bool | None = None,
) -> dict[str, str]:
    """Validate and build a GIFT-Eval-style submission metadata object."""

    normalized_model = _required_string(model, label="model")
    normalized_type = _required_string(model_type, label="model_type").lower()
    if normalized_type not in GIFT_EVAL_MODEL_TYPES:
        raise BridgeCompatibilityError(
            f"GIFT-Eval model_type must be one of {list(GIFT_EVAL_MODEL_TYPES)}."
        )
    leakage = _required_string(testdata_leakage, label="testdata_leakage")
    if leakage not in {"Yes", "No"}:
        raise BridgeCompatibilityError(
            "GIFT-Eval testdata_leakage must be 'Yes' or 'No'."
        )
    replication = _required_string(
        replication_code_available, label="replication_code_available"
    )
    if replication not in {"Yes", "No"}:
        raise BridgeCompatibilityError(
            "GIFT-Eval replication_code_available must be 'Yes' or 'No'."
        )
    if used_gift_eval_training_data is not None and type(
        used_gift_eval_training_data
    ) is not bool:
        raise TypeError("used_gift_eval_training_data must be bool or None.")
    if normalized_type == "zero-shot":
        if leakage != "No":
            raise BridgeCompatibilityError(
                "GIFT-Eval zero-shot submissions must declare no test-data leakage."
            )
        if used_gift_eval_training_data is not False:
            raise BridgeCompatibilityError(
                "GIFT-Eval zero-shot classification requires an explicit declaration "
                "that no GIFT-Eval training split was used."
            )

    return {
        "model": normalized_model,
        "model_type": normalized_type,
        "model_dtype": _required_string(model_dtype, label="model_dtype"),
        "model_link": _required_string(model_link, label="model_link"),
        "code_link": _required_string(code_link, label="code_link"),
        "org": _required_string(org, label="org"),
        "testdata_leakage": leakage,
        "replication_code_available": replication,
    }


def validate_gift_eval_result_rows(
    rows: Iterable[Mapping[str, Any]],
    *,
    expected_config_count: int | None = None,
) -> tuple[dict[str, Any], ...]:
    """Validate external GIFT-Eval CSV rows without importing them as evidence."""

    if expected_config_count is not None and (
        type(expected_config_count) is not int or expected_config_count < 1
    ):
        raise ValueError("expected_config_count must be None or a positive integer.")

    normalized: list[dict[str, Any]] = []
    datasets: set[str] = set()
    models: set[str] = set()
    expected_columns = set(GIFT_EVAL_RESULT_COLUMNS)
    for index, raw in enumerate(rows):
        if not isinstance(raw, Mapping):
            raise TypeError(f"GIFT-Eval result row {index} must be a mapping.")
        actual_columns = set(raw)
        if actual_columns != expected_columns:
            missing = sorted(expected_columns - actual_columns)
            extra = sorted(actual_columns - expected_columns)
            raise BridgeCompatibilityError(
                f"GIFT-Eval result row {index} schema mismatch; "
                f"missing={missing}, extra={extra}."
            )
        row = dict(raw)
        dataset = _required_string(row["dataset"], label="result dataset")
        model = _required_string(row["model"], label="result model")
        if len(dataset.split("/")) != 3:
            raise BridgeCompatibilityError(
                "GIFT-Eval result dataset must use "
                "'<dataset>/<frequency>/<term>' format."
            )
        if dataset in datasets:
            raise BridgeCompatibilityError(
                f"duplicate GIFT-Eval dataset result row: {dataset!r}."
            )
        datasets.add(dataset)
        models.add(model)
        _required_string(row["domain"], label="result domain")
        _positive_int(row["num_variates"], label="result num_variates")
        for column in _GIFT_METRIC_COLUMNS:
            value = row[column]
            if isinstance(value, bool):
                raise BridgeCompatibilityError(
                    f"GIFT-Eval metric column {column!r} must contain a finite number."
                )
            try:
                numeric = float(value)
            except (TypeError, ValueError) as exc:
                raise BridgeCompatibilityError(
                    f"GIFT-Eval metric column {column!r} must contain a finite number."
                ) from exc
            if not math.isfinite(numeric):
                raise BridgeCompatibilityError(
                    f"GIFT-Eval metric column {column!r} must contain a finite number."
                )
            row[column] = numeric
        normalized.append(row)

    if len(models) > 1:
        raise BridgeCompatibilityError(
            "one GIFT-Eval result file must contain exactly one model."
        )
    if expected_config_count is not None and len(normalized) != expected_config_count:
        raise BridgeCompatibilityError(
            "GIFT-Eval result row count mismatch: "
            f"expected {expected_config_count}, got {len(normalized)}."
        )
    return tuple(normalized)
