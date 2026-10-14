from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from tsfm_lab.diagnostics.electricity_real_smoke import (
    DE_LU_REAL_DATA_SMOKE_CASES,
    ElectricityRealDataSmokeEvidence,
    ElectricityRealSmokeObservation,
    validate_real_smoke_case_matrix,
)
from tsfm_lab.domains.electricity import (
    DE_LU_DAY_AHEAD_SCOPE,
    compile_electricity_day_ahead_request,
    day_ahead_decision_for_delivery_day,
    electricity_dataset_freeze_manifest_from_payload,
    freeze_smard_day_ahead_price_dataset,
    information_contracts_from_payload,
    source_ledger_from_payload,
)
from tsfm_lab.evaluation import (
    EvaluationPlan,
    EvaluationTarget,
    MetricSpec,
    build_evaluation_evidence,
    build_evaluation_request,
    evaluate_request,
)
from tsfm_lab.evaluation.records import MetricStatus
from tsfm_lab.execution import ExecutionCoordinator, InProcessProvider
from tsfm_lab.execution.adapter import ForecastAdapterSession
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.job import ForecastJob, ModelRoute
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore

_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_ROOT = _ROOT / "data_manifests" / "electricity" / "de_lu"
_DEFAULT_FREEZE = _MANIFEST_ROOT / "dataset_freeze_v1.json"
_DEFAULT_OUTPUT = _ROOT / ".artifacts" / "electricity" / "de_lu" / "a6_real_data_smoke.json"
_TARGET_ASSET_ID = "smard_de_lu_day_ahead_price"
_RUN_ID = "a6-de-lu-real-data-smoke-v1"


def _load_contracts():
    source_payload = json.loads((_MANIFEST_ROOT / "sources.json").read_text(encoding="utf-8"))
    information_payload = json.loads(
        (_MANIFEST_ROOT / "information_contracts.json").read_text(encoding="utf-8")
    )
    sources = source_ledger_from_payload(source_payload)
    contracts = information_contracts_from_payload(information_payload)
    source = next(item for item in sources if item.asset_id == _TARGET_ASSET_ID)
    return contracts, source


def _load_committed_freeze(path: Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload, electricity_dataset_freeze_manifest_from_payload(payload)


def _evaluation_plan() -> EvaluationPlan:
    return EvaluationPlan(
        metrics=(MetricSpec.from_dict("mae"), MetricSpec.from_dict("rmse")),
        plan_name="a6-real-data-point-metrics",
    )


def _route(model_name: str, *, seasonal_period: int) -> ModelRoute:
    if model_name == "last_value":
        return ModelRoute.from_dict("last_value")
    if model_name == "seasonal_naive":
        return ModelRoute.from_dict(
            "seasonal_naive",
            adapter_kwargs={"seasonal_period": seasonal_period},
        )
    raise ValueError(f"unsupported A6 smoke model: {model_name!r}.")


def run_real_data_smoke(
    raw_paths: tuple[Path, ...],
    *,
    committed_freeze_path: Path = _DEFAULT_FREEZE,
) -> ElectricityRealDataSmokeEvidence:
    """Regenerate A5 and execute real DE-LU market days through the durable runtime."""

    validate_real_smoke_case_matrix()
    contracts, source = _load_contracts()
    committed_payload, committed_freeze = _load_committed_freeze(committed_freeze_path)
    bundle = freeze_smard_day_ahead_price_dataset(
        raw_paths,
        source_asset=source,
        information_contracts=contracts,
        start_delivery_day=committed_freeze.start_delivery_day,
        end_delivery_day=committed_freeze.end_delivery_day,
    )
    if bundle.manifest.to_dict() != committed_payload:
        raise RuntimeError(
            "A6 refuses to execute because regenerated A5 freeze does not match "
            "the committed dataset_freeze_v1.json."
        )

    partitions = {item.freeze.partition_id: item for item in bundle.partitions}
    partition_revisions = tuple(
        (item.freeze.partition_id, item.manifest.data_revision) for item in bundle.partitions
    )
    plan = _evaluation_plan()
    observations: list[ElectricityRealSmokeObservation] = []

    with tempfile.TemporaryDirectory(prefix="tsfm-a6-real-smoke-") as tmp:
        store = FileRunStore(Path(tmp) / "runs")
        store.start_run(_RUN_ID)
        session = ForecastAdapterSession(session_id="a6-real-data-smoke-session")
        provider = InProcessProvider(adapter_session=session)
        coordinator = ExecutionCoordinator(store, provider)
        try:
            for case in DE_LU_REAL_DATA_SMOKE_CASES:
                partition = partitions.get(case.partition_id)
                if partition is None:
                    raise RuntimeError(
                        f"frozen A5 bundle has no partition {case.partition_id!r}."
                    )
                if partition.freeze.regime_id != case.regime_id:
                    raise RuntimeError("A6 case resolved to the wrong frozen market regime.")
                decision = day_ahead_decision_for_delivery_day(
                    DE_LU_DAY_AHEAD_SCOPE,
                    case.delivery_day,
                )
                compilation = compile_electricity_day_ahead_request(
                    partition.dataset,
                    partition.manifest,
                    decision,
                    base_task_id=f"a6-de-lu-{case.case_id}",
                    series_key=("DE-LU",),
                    snapshots=None,
                    snapshot_features=(),
                    deterministic_future_features=(),
                    observed_publication_delays={},
                    context_length=case.context_length,
                    quantiles=(),
                )
                if compilation.request.horizon != case.expected_horizon:
                    raise RuntimeError(
                        f"A6 case {case.case_id!r} horizon changed from A1 truth: "
                        f"{compilation.request.horizon} != {case.expected_horizon}."
                    )
                request_sha = forecast_request_fingerprint(compilation.request)
                target = EvaluationTarget.from_window(compilation.window)

                for model_name in ("last_value", "seasonal_naive"):
                    route = _route(model_name, seasonal_period=case.seasonal_period)
                    job = ForecastJob(
                        run_id=_RUN_ID,
                        request=compilation.request,
                        model_route=route,
                    )
                    coordinator.schedule_job(job)
                    coordinator.execute_job(job)
                    state = store.load_state(_RUN_ID)
                    if state.jobs[job.job_id].status is not JobStatus.COMMITTED:
                        raise RuntimeError("A6 forecast job did not reach durable COMMITTED state.")

                    evaluation_request = build_evaluation_request(
                        store,
                        _RUN_ID,
                        job.job_id,
                        target,
                    )
                    records = evaluate_request(evaluation_request, plan=plan)
                    if len(records) != 2 or any(
                        record.status is not MetricStatus.COMPUTED or record.value is None
                        for record in records
                    ):
                        raise RuntimeError("A6 requires finite computed MAE and RMSE records.")
                    evidence = build_evaluation_evidence(_RUN_ID, plan, records)
                    metrics = tuple(
                        sorted((record.metric_name, float(record.value)) for record in records)
                    )
                    if evaluation_request.request_fingerprint != request_sha:
                        raise RuntimeError(
                            "persisted forecast request fingerprint changed across execution."
                        )
                    observations.append(
                        ElectricityRealSmokeObservation(
                            case_id=case.case_id,
                            model_name=model_name,
                            horizon=case.expected_horizon,
                            task_fingerprint=compilation.task.fingerprint(),
                            request_fingerprint=request_sha,
                            job_id=job.job_id,
                            model_route_fingerprint=route.fingerprint(),
                            forecast_artifact_sha256=(
                                evaluation_request.forecast_artifact_sha256
                            ),
                            target_fingerprint=evaluation_request.target_fingerprint,
                            evaluation_evidence_id=evidence.evidence_id,
                            metrics=metrics,
                        )
                    )
        finally:
            provider.close()

    return ElectricityRealDataSmokeEvidence(
        freeze_id=bundle.manifest.freeze_id,
        freeze_sha256=bundle.manifest.freeze_sha256,
        partition_revisions=partition_revisions,
        cases=DE_LU_REAL_DATA_SMOKE_CASES,
        observations=tuple(observations),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Execute the A6 DE-LU real-data smoke from the immutable A5 freeze through "
            "ForecastRequest, baseline adapters, durable commit, and evaluation evidence."
        )
    )
    parser.add_argument("raw_paths", nargs="+", type=Path, help="Official SMARD raw CSV exports.")
    parser.add_argument(
        "--freeze-manifest",
        type=Path,
        default=_DEFAULT_FREEZE,
        help="Committed A5 dataset freeze manifest.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_DEFAULT_OUTPUT,
        help="Machine-readable A6 smoke evidence JSON.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail unless regenerated A6 evidence exactly matches --output.",
    )
    return parser


def main() -> int:
    args = _parser().parse_args()
    evidence = run_real_data_smoke(
        tuple(args.raw_paths),
        committed_freeze_path=args.freeze_manifest,
    )
    payload = evidence.to_dict()
    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        if not args.output.is_file():
            raise FileNotFoundError(f"A6 evidence file does not exist: {args.output}")
        committed = json.loads(args.output.read_text(encoding="utf-8"))
        if committed != payload:
            raise SystemExit("regenerated A6 real-data smoke evidence does not match --output")
        print(f"OK {evidence.evidence_id}")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"WROTE {args.output} {evidence.evidence_id}")
    for observation in evidence.observations:
        metrics = dict(observation.metrics)
        print(
            f"{observation.case_id:15s} {observation.model_name:14s} "
            f"H={observation.horizon:3d} "
            f"MAE={metrics['mae']:.6f} RMSE={metrics['rmse']:.6f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
