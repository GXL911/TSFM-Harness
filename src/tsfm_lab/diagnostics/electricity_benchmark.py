"""A7 reconstruction v2: frozen reference matrix, saved forecasts and replay.

This bounded baseline reference uses canonical jobs/artifacts/evaluation without
claiming durable runtime events or interrupted-run recovery. Historical staging
v1 remains separate: its missing implementation/ledger are not reconstructed by
matching its reported scores.
"""

from __future__ import annotations

import json
from math import fsum
from pathlib import Path

from tsfm_lab._internal.artifact_io import read_json, write_json, verify_manifest, write_manifest
from tsfm_lab._internal.canonical import fingerprint_json, sha256_bytes, canonical_json
from tsfm_lab.core.forecast_artifact import (
    forecast_result_artifact_bytes,
    forecast_result_from_artifact_bytes,
)
from tsfm_lab.diagnostics.electricity_benchmark_io import read_table, write_table
from tsfm_lab.domains.electricity.benchmark_protocol import (
    baseline_period_for_partition,
    benchmark_protocol_from_payload,
    build_de_lu_benchmark_protocol,
)
from tsfm_lab.domains.electricity.compile import ElectricityDayAheadCompiler
from tsfm_lab.domains.electricity.freeze import (
    electricity_dataset_freeze_manifest_from_payload,
    freeze_smard_day_ahead_price_dataset,
)
from tsfm_lab.domains.electricity.information import information_contracts_from_payload
from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    day_ahead_decision_for_delivery_day,
)
from tsfm_lab.domains.electricity.source import source_ledger_from_payload
from tsfm_lab.evaluation.contracts import EvaluationRequest, EvaluationTarget
from tsfm_lab.evaluation.engine import evaluate_request
from tsfm_lab.evaluation.evidence import build_evaluation_evidence
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.evaluation.records import finalize_reduction, ReductionKind
from tsfm_lab.execution.adapter import ForecastAdapterSession
from tsfm_lab.runtime.job import ForecastJob, ModelRoute
from tsfm_lab.study.provenance import repository_provenance, source_hashes

_RUN_ID = "a7-de-lu-reconstruction-v2"
_PLAN = EvaluationPlan(
    (MetricSpec.from_dict("mae"), MetricSpec.from_dict("rmse")), plan_name=_RUN_ID
)


def _route(baseline, origin):
    period = baseline_period_for_partition(baseline, mtu_minutes=origin.mtu_minutes)
    return ModelRoute.from_dict(
        baseline.model_name, adapter_kwargs={} if period is None else {"seasonal_period": period}
    )


def _compile(compiler, origin):
    result = compiler.compile(
        day_ahead_decision_for_delivery_day(DE_LU_DAY_AHEAD_SCOPE, origin.delivery_day),
        base_task_id="a7-de-lu-reconstruction-v2",
        series_key=("DE-LU",),
        context_length=origin.context_length,
        quantiles=(),
        observed_publication_delays={},
    )
    if (result.request.origin.target_start_index, result.request.horizon) != (
        origin.target_start_index,
        origin.horizon,
    ):
        raise ValueError("A7 compilation differs from the frozen origin geometry.")
    return result


def _identity(job, target, origin, baseline):
    identity = {
        "origin_id": origin.origin_id,
        "baseline_id": baseline.baseline_id,
        "partition_id": origin.partition_id,
        "topology": origin.topology,
        "horizon": origin.horizon,
        "mtu_minutes": origin.mtu_minutes,
        "task_fingerprint": job.request.task_fingerprint,
        "request_fingerprint": job.request_fingerprint,
        "route": job.model_route.to_dict(),
        "job_id": job.job_id,
        "target_fingerprint": target.fingerprint(),
    }
    return {"cell_id": fingerprint_json(identity), **identity}


def _load(output):
    freeze = electricity_dataset_freeze_manifest_from_payload(read_json(output / "freeze.json"))
    protocol = benchmark_protocol_from_payload(read_json(output / "protocol.json"), freeze=freeze)
    compilers = {
        p.partition_id: ElectricityDayAheadCompiler(
            read_table(output / "tables" / f"{p.partition_id}.json"), p.dataset_manifest
        )
        for p in freeze.partitions
    }
    return freeze, protocol, compilers


def _jobs(protocol, compilers):
    for origin in protocol.origins:
        compilation = _compile(compilers[origin.partition_id], origin)
        target = EvaluationTarget.from_window(compilation.window)
        for baseline in protocol.baselines:
            job = ForecastJob(_RUN_ID, compilation.request, _route(baseline, origin))
            yield job, target, _identity(job, target, origin, baseline)


def prepare_benchmark(raw_paths, output, *, manifest_root):
    """Rebuild exact A5 from original bytes; freeze all 2,835 cells before inference."""
    output, manifest_root = Path(output), Path(manifest_root)
    if output.exists() and any(output.iterdir()):
        raise ValueError("A7 output must be an empty directory.")
    freeze = electricity_dataset_freeze_manifest_from_payload(
        read_json(manifest_root / "dataset_freeze_v1.json")
    )
    contracts = information_contracts_from_payload(
        read_json(manifest_root / "information_contracts.json")
    )
    source = next(
        s
        for s in source_ledger_from_payload(read_json(manifest_root / "sources.json"))
        if s.asset_id == freeze.source_asset_id
    )
    bundle = freeze_smard_day_ahead_price_dataset(
        raw_paths,
        source_asset=source,
        information_contracts=contracts,
        start_delivery_day=freeze.start_delivery_day,
        end_delivery_day=freeze.end_delivery_day,
    )
    if bundle.manifest.to_dict() != freeze.to_dict():
        raise ValueError("original bytes do not regenerate the exact A5 freeze.")
    protocol = build_de_lu_benchmark_protocol(freeze)
    benchmark_protocol_from_payload(
        read_json(manifest_root / "benchmark_protocol_v1.json"), freeze=freeze
    )
    write_json(output / "freeze.json", freeze.to_dict())
    write_json(output / "protocol.json", protocol.to_dict())
    for partition in bundle.partitions:
        write_table(output / "tables" / f"{partition.freeze.partition_id}.json", partition.dataset)
    _, _, compilers = _load(output)
    cells = [identity for _, _, identity in _jobs(protocol, compilers)]
    plan = {"schema_version": 2, "protocol_id": protocol.protocol_id, "cells": cells}
    plan["fingerprint"] = fingerprint_json(plan)
    write_json(output / "plan.json", plan)
    return {
        "expected_cells": len(cells),
        "origins": len(protocol.origins),
        "plan_fingerprint": plan["fingerprint"],
    }


def _score(job, target, forecast_bytes):
    forecast = forecast_result_from_artifact_bytes(forecast_bytes)
    if forecast.model_name != job.model_route.model_name:
        raise ValueError("forecast model differs from the frozen route.")
    evaluation = EvaluationRequest(
        run_id=_RUN_ID,
        job_id=job.job_id,
        task_fingerprint=job.request.task_fingerprint,
        request_fingerprint=job.request_fingerprint,
        model_route_fingerprint=job.model_route.fingerprint(),
        runtime_policy_fingerprint=job.runtime_policy.fingerprint(),
        series_key=job.request.series_key,
        origin=job.request.origin,
        forecast_artifact_name="forecast.json",
        forecast_artifact_sha256=sha256_bytes(forecast_bytes),
        forecast_request=job.request,
        forecast=forecast,
        target=target,
    )
    metrics = evaluate_request(evaluation, _PLAN)
    if any(m.status.value != "computed" for m in metrics):
        raise ValueError("A7 requires both point metrics computed.")
    return [m.to_dict() for m in metrics], build_evaluation_evidence(
        _RUN_ID, _PLAN, metrics
    ).evidence_id


def summarize_cells(protocol, cells):
    """Domain aggregation across varying day-task identities, using canonical statistics."""
    counts = {
        status: sum(c["status"] == status for c in cells)
        for status in ("computed", "forecast_failed", "evaluation_failed")
    }
    groups = []
    for baseline in protocol.baselines:
        selected = [c for c in cells if c["baseline_id"] == baseline.baseline_id]
        slices = [("duration_micro", None, None, selected)]
        for partition in sorted({c["partition_id"] for c in selected}):
            part = [c for c in selected if c["partition_id"] == partition]
            slices += [
                ("partition_micro", partition, None, part),
                ("daily_macro", partition, None, part),
            ]
            slices += [
                ("dst_micro", partition, topology, [c for c in part if c["topology"] == topology])
                for topology in ("normal", "dst_short", "dst_long")
                if any(c["topology"] == topology for c in part)
            ]
        for aggregation, partition, topology, group in slices:
            for metric in ("mae", "rmse"):
                good = [
                    (c, next(m for m in c["metrics"] if m["metric_name"] == metric))
                    for c in group
                    if c["status"] == "computed"
                ]
                numerator = normalizer = value = None
                if good:
                    if aggregation == "daily_macro":
                        value = fsum(m["value"] for _, m in good) / len(good)
                    else:
                        numerator = fsum(
                            m["numerator"]
                            * (c["mtu_minutes"] if aggregation == "duration_micro" else 1)
                            for c, m in good
                        )
                        normalizer = fsum(
                            m["normalizer"]
                            * (c["mtu_minutes"] if aggregation == "duration_micro" else 1)
                            for c, m in good
                        )
                        value = finalize_reduction(
                            ReductionKind.MEAN if metric == "mae" else ReductionKind.ROOT_MEAN,
                            numerator=numerator,
                            normalizer=normalizer,
                        )
                groups.append(
                    {
                        "aggregation": aggregation,
                        "baseline_id": baseline.baseline_id,
                        "partition_id": partition,
                        "topology": topology,
                        "metric_name": metric,
                        "expected_cells": len(group),
                        "computed_cells": len(good),
                        "numerator": numerator,
                        "normalizer": normalizer,
                        "value": value,
                    }
                )
    return {
        "schema_version": 2,
        "protocol_id": protocol.protocol_id,
        "expected_cells": len(cells),
        "counts": counts,
        "strict_acceptance": counts["computed"] == len(protocol.origins) * len(protocol.baselines),
        "aggregates": groups,
    }


def run_benchmark(output, *, progress=None, session=None):
    output = Path(output)
    if (output / "run.json").exists():
        raise ValueError("A7 benchmark was already started; prepare a fresh directory.")
    _, protocol, compilers = _load(output)
    plan = read_json(output / "plan.json")
    _check_plan(plan, protocol, compilers)
    representatives = {o.partition_id: o for o in protocol.origins}.values()
    routes = {
        _route(b, o).fingerprint(): _route(b, o)
        for o in representatives
        for b in protocol.baselines
    }
    write_json(output / "run.json", repository_provenance(model_routes=tuple(routes.values())))
    own_session = session is None
    session = session or ForecastAdapterSession()
    cells = []
    try:
        for job, target, identity in _jobs(protocol, compilers):
            row = dict(identity)
            try:
                forecast = session.execute(job.request, job.model_route).forecast
                data = forecast_result_artifact_bytes(forecast)
            except Exception as exc:
                row.update(status="forecast_failed", error_type=type(exc).__name__, error=str(exc))
            else:
                row.update(forecast=json.loads(data), forecast_artifact_sha256=sha256_bytes(data))
                try:
                    metrics, evidence_id = _score(job, target, data)
                    row.update(
                        status="computed", metrics=metrics, evaluation_evidence_id=evidence_id
                    )
                except Exception as exc:
                    row.update(
                        status="evaluation_failed", error_type=type(exc).__name__, error=str(exc)
                    )
            cells.append(row)
            if progress and len(cells) % 150 == 0:
                progress(f"A7: {len(cells)}/{len(plan['cells'])} cells retained")
    finally:
        if own_session:
            session.close()
    ledger = {"schema_version": 2, "plan_fingerprint": plan["fingerprint"], "cells": cells}
    write_json(output / "ledger.json", ledger)
    summary = summarize_cells(protocol, cells)
    summary["cell_ledger_sha256"] = fingerprint_json(ledger)
    write_json(output / "summary.json", summary)
    write_manifest(output)
    verify_benchmark(output)
    return summary


def _check_plan(plan, protocol, compilers):
    expected = {
        "schema_version": 2,
        "protocol_id": protocol.protocol_id,
        "cells": [identity for _, _, identity in _jobs(protocol, compilers)],
    }
    expected["fingerprint"] = fingerprint_json(expected)
    if plan != expected:
        raise ValueError("A7 plan does not reproduce the complete frozen matrix.")


def verify_benchmark(output, *, verify_source=False):
    """Verify retained normalized A5 tables, every request/job, forecast and score."""
    output = Path(output)
    if not (output / "manifest.json").is_file():
        raise ValueError("completed A7 benchmark requires an exact file manifest.")
    verify_manifest(output)
    if verify_source and read_json(output / "run.json")["source_hashes"] != source_hashes():
        raise ValueError("current source differs from the recorded A7 executing source.")
    _, protocol, compilers = _load(output)
    plan, ledger = read_json(output / "plan.json"), read_json(output / "ledger.json")
    _check_plan(plan, protocol, compilers)
    if ledger["schema_version"] != 2 or ledger["plan_fingerprint"] != plan["fingerprint"]:
        raise ValueError("ledger differs from the frozen A7 plan.")
    cells = ledger["cells"]
    if len(cells) != len(plan["cells"]):
        raise ValueError("A7 ledger lost planned cells.")
    for (job, target, identity), row in zip(_jobs(protocol, compilers), cells):
        if any(row.get(k) != v for k, v in identity.items()):
            raise ValueError("ledger cell differs from the planned request/job/target.")
        if row["status"] in {"computed", "evaluation_failed"}:
            data = canonical_json(row["forecast"]).encode("utf-8")
            if sha256_bytes(data) != row["forecast_artifact_sha256"]:
                raise ValueError("forecast artifact checksum differs from the ledger.")
            if row["status"] == "computed":
                metrics, evidence_id = _score(job, target, data)
                if metrics != row["metrics"] or evidence_id != row["evaluation_evidence_id"]:
                    raise ValueError("A7 scores differ from independent replay.")
            else:
                try:
                    _score(job, target, data)
                except Exception as exc:
                    if type(exc).__name__ != row["error_type"] or str(exc) != row["error"]:
                        raise ValueError("A7 evaluation failure differs on replay.") from exc
                else:
                    raise ValueError("reported A7 evaluation failure succeeds on replay.")
        elif (
            row["status"] != "forecast_failed" or not row.get("error_type") or not row.get("error")
        ):
            raise ValueError("unknown or incomplete A7 cell outcome.")
    summary = summarize_cells(protocol, cells)
    summary["cell_ledger_sha256"] = fingerprint_json(ledger)
    if summary != read_json(output / "summary.json"):
        raise ValueError("A7 summary differs from replayed sufficient statistics.")
    return summary
