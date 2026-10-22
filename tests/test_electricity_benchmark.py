"""A7 geometry, owned batch compilation and independently replayed reference cells."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from tsfm_lab._internal.artifact_io import read_json, write_json, write_manifest
from tsfm_lab.diagnostics import electricity_benchmark as benchmark
from tsfm_lab.diagnostics.electricity_benchmark_io import write_table
from tsfm_lab.domains.electricity.benchmark_protocol import build_de_lu_benchmark_protocol
from tsfm_lab.domains.electricity.compile import (
    ElectricityDayAheadCompiler,
    compile_electricity_day_ahead_request,
)
from tsfm_lab.domains.electricity.data import build_electricity_dataset
from tsfm_lab.domains.electricity.freeze import electricity_dataset_freeze_manifest_from_payload
from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    day_ahead_decision_for_delivery_day,
    market_calendar,
)
from tsfm_lab.runtime.codec import forecast_request_to_dict
from tsfm_lab.tasks.dataset import DatasetSpec

ROOT = Path(__file__).parents[1]
MANIFESTS = ROOT / "data_manifests/electricity/de_lu"


def synthetic_dataset(start, end, *, frequency, manifest=None):
    frame = market_calendar(DE_LU_DAY_AHEAD_SCOPE, start_delivery_day=start, end_delivery_day=end)
    frame["day_ahead_price"] = np.arange(len(frame), dtype=float) / 10 - 50
    spec = DatasetSpec(
        dataset_id=manifest.dataset_id if manifest else "synthetic-a7",
        target_columns=("day_ahead_price",),
        frequency=frequency,
        timezone="Europe/Berlin",
        time_column="delivery_start_utc",
        series_id_columns=("bidding_zone",),
    )
    return build_electricity_dataset(
        spec,
        frame,
        normalization_version=manifest.normalization_version if manifest else "synthetic-v1",
        source_artifact_digests=manifest.source_artifact_digests if manifest else (),
        semantic_input_digests=manifest.semantic_input_digests if manifest else (),
    )


@pytest.mark.parametrize(
    "start,end,frequency,horizon",
    [
        ("2024-01-01", "2024-01-16", "60min", 24),
        ("2024-03-16", "2024-03-31", "60min", 23),
        ("2024-10-12", "2024-10-27", "60min", 25),
        ("2026-01-01", "2026-01-16", "15min", 96),
        ("2026-03-14", "2026-03-29", "15min", 92),
        ("2025-10-11", "2025-10-26", "15min", 100),
    ],
)
def test_owned_batch_equals_one_shot_for_all_market_topologies(start, end, frequency, horizon):
    dataset, manifest = synthetic_dataset(start, end, frequency=frequency)
    decision = day_ahead_decision_for_delivery_day(DE_LU_DAY_AHEAD_SCOPE, end)
    kwargs = dict(
        base_task_id="parity",
        series_key=("DE-LU",),
        context_length=336 if frequency == "60min" else 1344,
        quantiles=(),
    )
    expected = compile_electricity_day_ahead_request(dataset, manifest, decision, **kwargs)
    compiler = ElectricityDayAheadCompiler(dataset, manifest)
    actual = compiler.compile(decision, **kwargs)
    assert actual.task.to_dict() == expected.task.to_dict()
    assert forecast_request_to_dict(actual.request) == forecast_request_to_dict(expected.request)
    assert actual.request.horizon == horizon
    np.testing.assert_array_equal(
        actual.window.evaluation_target, expected.window.evaluation_target
    )
    dataset.frame["day_ahead_price"] = 1e9
    assert forecast_request_to_dict(
        compiler.compile(decision, **kwargs).request
    ) == forecast_request_to_dict(expected.request)
    with pytest.raises(ValueError, match="content_sha256"):
        compile_electricity_day_ahead_request(dataset, manifest, decision, **kwargs)


def prepare_synthetic(output):
    """Small new synthetic freeze for tests; never published as real-data evidence."""
    original = electricity_dataset_freeze_manifest_from_payload(
        read_json(MANIFESTS / "dataset_freeze_v1.json")
    )
    parts, compilers = [], {}
    for part, start, end in zip(
        original.partitions, ("2025-09-15", "2025-10-01"), ("2025-09-30", "2025-10-15")
    ):
        dataset, manifest = synthetic_dataset(
            start, end, frequency=part.frequency, manifest=part.dataset_manifest
        )
        parts.append(
            replace(part, start_delivery_day=start, end_delivery_day=end, dataset_manifest=manifest)
        )
        write_table(output / "tables" / f"{part.partition_id}.json", dataset)
        compilers[part.partition_id] = ElectricityDayAheadCompiler(dataset, manifest)
    freeze = replace(
        original,
        start_delivery_day="2025-09-15",
        end_delivery_day="2025-10-15",
        partitions=tuple(parts),
    )
    protocol = build_de_lu_benchmark_protocol(freeze)
    write_json(output / "freeze.json", freeze.to_dict())
    write_json(output / "protocol.json", protocol.to_dict())
    plan = {
        "schema_version": 2,
        "protocol_id": protocol.protocol_id,
        "cells": [row for _, _, row in benchmark._jobs(protocol, compilers)],
    }
    plan["fingerprint"] = benchmark.fingerprint_json(plan)
    write_json(output / "plan.json", plan)
    return protocol


def test_full_committed_protocol_regenerates_exactly():
    freeze = electricity_dataset_freeze_manifest_from_payload(
        read_json(MANIFESTS / "dataset_freeze_v1.json")
    )
    protocol = build_de_lu_benchmark_protocol(freeze)
    assert protocol.to_dict() == read_json(MANIFESTS / "benchmark_protocol_v1.json")
    assert len(protocol.origins) == 945
    assert sum(o.horizon for o in protocol.origins) == 45719


def test_reference_run_and_replay_keep_all_predictions_and_denominators(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    prepare_synthetic(first)
    prepare_synthetic(second)
    summary = benchmark.run_benchmark(first)
    assert summary["expected_cells"] == 9
    assert summary["counts"]["computed"] == 9 and summary["strict_acceptance"]
    assert benchmark.verify_benchmark(first) == summary
    assert benchmark.run_benchmark(second) == summary
    assert read_json(first / "ledger.json") == read_json(second / "ledger.json")
    with pytest.raises(ValueError, match="already started"):
        benchmark.run_benchmark(first)


@pytest.mark.parametrize(
    "corruption", ["denominator", "forecast", "score", "summary", "table", "plan"]
)
def test_replay_rejects_rehashed_semantic_tampering(tmp_path, corruption):
    prepare_synthetic(tmp_path)
    benchmark.run_benchmark(tmp_path)
    name = {"summary": "summary.json", "table": "tables/h60.json", "plan": "plan.json"}.get(
        corruption, "ledger.json"
    )
    path = tmp_path / name
    raw = read_json(path)
    if corruption == "denominator":
        raw["cells"].pop()
    elif corruption == "forecast":
        raw["cells"][0]["forecast"]["point"]["values"][0][0] += 1
    elif corruption == "score":
        raw["cells"][0]["metrics"][0]["value"] += 1
    elif corruption == "summary":
        raw["aggregates"][0]["value"] += 1
    elif corruption == "plan":
        raw["cells"].reverse()
    else:
        next(c for c in raw["columns"] if c["name"] == "day_ahead_price")["values"][0] = (
            999.0
        ).hex()
    write_json(path, raw)
    write_manifest(tmp_path)
    with pytest.raises(ValueError):
        benchmark.verify_benchmark(tmp_path)


def test_failure_injection_retains_the_predeclared_matrix(tmp_path):
    prepare_synthetic(tmp_path)

    class FailingSession:
        def execute(self, request, route):
            raise RuntimeError("injected backend failure")

    summary = benchmark.run_benchmark(tmp_path, session=FailingSession())
    assert summary["expected_cells"] == 9
    assert summary["counts"]["forecast_failed"] == 9
    assert not summary["strict_acceptance"]
    assert benchmark.verify_benchmark(tmp_path) == summary


def test_duration_micro_weights_minutes_and_reduces_squared_errors_before_root():
    from types import SimpleNamespace

    protocol = SimpleNamespace(
        baselines=(SimpleNamespace(baseline_id="control"),), origins=(1, 2), protocol_id="unit"
    )
    cells = [
        {
            "baseline_id": "control",
            "partition_id": partition,
            "topology": "normal",
            "status": "computed",
            "mtu_minutes": minutes,
            "metrics": [
                {"metric_name": "mae", "numerator": error, "normalizer": 1, "value": error},
                {"metric_name": "rmse", "numerator": error**2, "normalizer": 1, "value": error},
            ],
        }
        for partition, minutes, error in (("h60", 60, 2), ("m15", 15, 10))
    ]
    summary = benchmark.summarize_cells(protocol, cells)
    duration = {
        row["metric_name"]: row
        for row in summary["aggregates"]
        if row["aggregation"] == "duration_micro"
    }
    assert duration["mae"]["value"] == 3.6
    assert duration["rmse"]["value"] == pytest.approx((1740 / 75) ** 0.5)
    assert duration["rmse"]["normalizer"] == 75
