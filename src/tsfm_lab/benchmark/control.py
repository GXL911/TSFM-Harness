from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.plan import EvaluationPlan
from tsfm_lab.protocol.contracts import (
    ForecastOriginProtocol,
    forecast_protocol_fingerprint,
    forecast_protocol_payload,
    require_forecast_origin_protocol,
)
from tsfm_lab.protocol.plan import ForecastRequestPlan, materialize_request_plan
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _canonical_json(raw: dict[str, Any]) -> str:
    try:
        return json.dumps(
            raw,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise TypeError("benchmark identity must contain canonical JSON values.") from exc


def _fingerprint(raw: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(raw).encode("utf-8")).hexdigest()


def _validate_sha256(value: str, *, label: str) -> None:
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError(f"{label} must be a 64-character SHA-256 hex digest.")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{label} must be hexadecimal.") from exc


def _cell_identity_payload(
    *,
    benchmark_case_fingerprint: str,
    sut_fingerprint: str,
    repetition_id: int,
    request_fingerprint: str,
    expected_job_id: str,
) -> dict[str, Any]:
    return {
        "benchmark_case_fingerprint": benchmark_case_fingerprint,
        "sut_fingerprint": sut_fingerprint,
        "repetition_id": repetition_id,
        "request_fingerprint": request_fingerprint,
        "expected_job_id": expected_job_id,
    }


def _request_plan_identity_payload(
    plan: ForecastRequestPlan,
    *,
    request_fingerprints: tuple[str, ...],
) -> dict[str, Any]:
    return {
        "protocol": plan.protocol_payload,
        "protocol_fingerprint": plan.protocol_fingerprint,
        "request_count": len(request_fingerprints),
        "request_fingerprints": list(request_fingerprints),
    }


def rolling_origin_protocol_payload(protocol: RollingOriginProtocol) -> dict[str, Any]:
    """Compatibility helper for the frozen V0.9 rolling-origin identity."""

    if not isinstance(protocol, RollingOriginProtocol):
        raise TypeError("protocol must be a RollingOriginProtocol.")
    return forecast_protocol_payload(protocol)


def rolling_origin_protocol_fingerprint(protocol: RollingOriginProtocol) -> str:
    """Compatibility helper for callers that still name the rolling protocol."""

    if not isinstance(protocol, RollingOriginProtocol):
        raise TypeError("protocol must be a RollingOriginProtocol.")
    return forecast_protocol_fingerprint(protocol)


@dataclass(frozen=True)
class BenchmarkCaseSpec:
    """One model-independent forecasting case with one canonical request source.

    Legacy cases bind one fixed task plus one structural origin protocol. Plan-native
    cases bind an already-compiled ``ForecastRequestPlan`` whose requests may carry
    different task fingerprints and horizons. Exactly one source mode is authoritative.
    """

    case_id: str
    task: ForecastTaskSpec | None
    protocol: ForecastOriginProtocol | None
    evaluation_plan: EvaluationPlan
    required_metric_spec_fingerprints: tuple[str, ...] | None = None
    optional_metric_spec_fingerprints: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    request_plan: ForecastRequestPlan | None = None
    _request_fingerprints: tuple[str, ...] = field(
        init=False,
        repr=False,
        compare=False,
        default=(),
    )

    def __post_init__(self) -> None:
        if not isinstance(self.case_id, str) or not self.case_id.strip():
            raise ValueError("case_id must be a non-empty string.")
        object.__setattr__(self, "case_id", self.case_id.strip())

        if self.request_plan is None:
            if self.task is None or self.protocol is None:
                raise ValueError(
                    "legacy benchmark cases require both task and protocol when "
                    "request_plan is absent."
                )
            if not isinstance(self.task, ForecastTaskSpec):
                raise TypeError("task must be a ForecastTaskSpec.")
            require_forecast_origin_protocol(self.protocol)
        else:
            if not isinstance(self.request_plan, ForecastRequestPlan):
                raise TypeError("request_plan must be a ForecastRequestPlan.")
            if self.task is not None or self.protocol is not None:
                raise ValueError(
                    "plan-native benchmark cases must not also declare task or protocol."
                )
            request_fingerprints = tuple(
                forecast_request_fingerprint(request)
                for request in self.request_plan.requests
            )
            if len(request_fingerprints) != len(set(request_fingerprints)):
                raise ValueError(
                    "plan-native benchmark cases must not contain duplicate semantic requests."
                )
            object.__setattr__(
                self,
                "_request_fingerprints",
                tuple(sorted(request_fingerprints)),
            )

        if not isinstance(self.evaluation_plan, EvaluationPlan):
            raise TypeError("evaluation_plan must be an EvaluationPlan.")

        plan_fingerprints = tuple(
            metric.fingerprint() for metric in self.evaluation_plan.metrics
        )
        optional = tuple(self.optional_metric_spec_fingerprints)
        if self.required_metric_spec_fingerprints is None:
            optional_set = set(optional)
            required = tuple(
                fingerprint
                for fingerprint in plan_fingerprints
                if fingerprint not in optional_set
            )
        else:
            required = tuple(self.required_metric_spec_fingerprints)

        if len(required) != len(set(required)) or len(optional) != len(set(optional)):
            raise ValueError("required/optional metric fingerprints must be unique.")
        overlap = set(required) & set(optional)
        if overlap:
            raise ValueError("required and optional metric specs must not overlap.")
        classified = set(required) | set(optional)
        plan_set = set(plan_fingerprints)
        if classified != plan_set:
            raise ValueError(
                "every evaluation-plan metric must be classified exactly once as "
                "required or optional."
            )
        object.__setattr__(self, "required_metric_spec_fingerprints", required)
        object.__setattr__(self, "optional_metric_spec_fingerprints", optional)

        if not isinstance(self.tags, tuple) or not all(
            isinstance(tag, str) and tag.strip() for tag in self.tags
        ):
            raise TypeError("tags must be a tuple of non-empty strings.")
        object.__setattr__(self, "tags", tuple(tag.strip() for tag in self.tags))

    @classmethod
    def from_request_plan(
        cls,
        *,
        case_id: str,
        request_plan: ForecastRequestPlan,
        evaluation_plan: EvaluationPlan,
        required_metric_spec_fingerprints: tuple[str, ...] | None = None,
        optional_metric_spec_fingerprints: tuple[str, ...] = (),
        tags: tuple[str, ...] = (),
    ) -> BenchmarkCaseSpec:
        """Build a benchmark case whose denominator is one canonical request plan."""

        return cls(
            case_id=case_id,
            task=None,
            protocol=None,
            evaluation_plan=evaluation_plan,
            required_metric_spec_fingerprints=required_metric_spec_fingerprints,
            optional_metric_spec_fingerprints=optional_metric_spec_fingerprints,
            tags=tags,
            request_plan=request_plan,
        )

    @property
    def is_request_plan_native(self) -> bool:
        return self.request_plan is not None

    @property
    def request_fingerprints(self) -> tuple[str, ...]:
        return self._request_fingerprints

    @property
    def protocol_fingerprint(self) -> str:
        if self.request_plan is not None:
            return self.request_plan.protocol_fingerprint
        if self.protocol is None:
            raise RuntimeError("legacy benchmark case lost its protocol.")
        return forecast_protocol_fingerprint(self.protocol)

    @property
    def evaluation_plan_fingerprint(self) -> str:
        return self.evaluation_plan.fingerprint()

    def identity_payload(self) -> dict[str, Any]:
        evaluation_payload = {
            "evaluation_plan": self.evaluation_plan.identity_payload(),
            "evaluation_plan_fingerprint": self.evaluation_plan_fingerprint,
            "required_metric_spec_fingerprints": list(
                self.required_metric_spec_fingerprints or ()
            ),
            "optional_metric_spec_fingerprints": list(
                self.optional_metric_spec_fingerprints
            ),
        }
        if self.request_plan is not None:
            return {
                "request_plan": _request_plan_identity_payload(
                    self.request_plan,
                    request_fingerprints=self.request_fingerprints,
                ),
                **evaluation_payload,
            }
        if self.task is None or self.protocol is None:
            raise RuntimeError("legacy benchmark case lost task/protocol identity.")
        return {
            "task": self.task.to_dict(),
            "task_fingerprint": self.task.fingerprint(),
            "protocol": forecast_protocol_payload(self.protocol),
            "protocol_fingerprint": self.protocol_fingerprint,
            **evaluation_payload,
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.identity_payload())


@dataclass(frozen=True)
class BenchmarkSpec:
    """Deterministic model-independent benchmark definition."""

    benchmark_id: str
    benchmark_version: str
    cases: tuple[BenchmarkCaseSpec, ...]

    def __post_init__(self) -> None:
        for label, value in (
            ("benchmark_id", self.benchmark_id),
            ("benchmark_version", self.benchmark_version),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, value.strip())
        if not isinstance(self.cases, tuple) or not self.cases:
            raise ValueError("cases must be a non-empty tuple.")
        if not all(isinstance(case, BenchmarkCaseSpec) for case in self.cases):
            raise TypeError("cases must contain only BenchmarkCaseSpec objects.")
        case_ids = [case.case_id for case in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("benchmark case_id values must be unique.")

    def identity_payload(self) -> dict[str, Any]:
        return {
            "benchmark_version": self.benchmark_version,
            "cases": [
                {"case_id": case.case_id, **case.identity_payload()}
                for case in self.cases
            ],
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.identity_payload())

    def case_by_id(self, case_id: str) -> BenchmarkCaseSpec:
        for case in self.cases:
            if case.case_id == case_id:
                return case
        raise KeyError(case_id)


@dataclass(frozen=True)
class SystemUnderTestSpec:
    """Candidate forecasting system identity, separate from benchmark identity."""

    sut_id: str
    model_route: ModelRoute
    runtime_policy: RuntimePolicy = field(default_factory=RuntimePolicy)
    display_name: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.sut_id, str) or not self.sut_id.strip():
            raise ValueError("sut_id must be a non-empty string.")
        object.__setattr__(self, "sut_id", self.sut_id.strip())
        if not isinstance(self.model_route, ModelRoute):
            raise TypeError("model_route must be a ModelRoute.")
        if not isinstance(self.runtime_policy, RuntimePolicy):
            raise TypeError("runtime_policy must be a RuntimePolicy.")
        if self.display_name is not None:
            if not isinstance(self.display_name, str) or not self.display_name.strip():
                raise ValueError("display_name must be None or a non-empty string.")
            object.__setattr__(self, "display_name", self.display_name.strip())

    def identity_payload(self) -> dict[str, Any]:
        return {
            "model_route": self.model_route.to_dict(),
            "model_route_fingerprint": self.model_route.fingerprint(),
            "runtime_policy": self.runtime_policy.to_dict(),
            "runtime_policy_fingerprint": self.runtime_policy.fingerprint(),
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.identity_payload())


@dataclass(frozen=True)
class ExperimentSpec:
    """Bind one benchmark to a declared set of candidate systems and repetitions."""

    benchmark: BenchmarkSpec
    suts: tuple[SystemUnderTestSpec, ...]
    repetitions: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.benchmark, BenchmarkSpec):
            raise TypeError("benchmark must be a BenchmarkSpec.")
        if not isinstance(self.suts, tuple) or not self.suts:
            raise ValueError("suts must be a non-empty tuple.")
        if not all(isinstance(sut, SystemUnderTestSpec) for sut in self.suts):
            raise TypeError("suts must contain only SystemUnderTestSpec objects.")
        sut_ids = [sut.sut_id for sut in self.suts]
        if len(sut_ids) != len(set(sut_ids)):
            raise ValueError("sut_id values must be unique.")
        if type(self.repetitions) is not int or self.repetitions < 1:
            raise ValueError("repetitions must be a positive integer.")
        object.__setattr__(self, "suts", tuple(sorted(self.suts, key=lambda sut: sut.sut_id)))

    def identity_payload(self) -> dict[str, Any]:
        return {
            "benchmark_fingerprint": self.benchmark.fingerprint(),
            "suts": [
                {
                    "sut_id": sut.sut_id,
                    "sut_fingerprint": sut.fingerprint(),
                    "sut": sut.identity_payload(),
                }
                for sut in self.suts
            ],
            "repetitions": self.repetitions,
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.identity_payload())


@dataclass(frozen=True)
class ExperimentCell:
    """One exact expected semantic job occurrence in an experiment matrix."""

    cell_id: str
    benchmark_case_id: str
    benchmark_case_fingerprint: str
    sut_id: str
    sut_fingerprint: str
    repetition_id: int
    task_fingerprint: str
    request_fingerprint: str
    model_route_fingerprint: str
    runtime_policy_fingerprint: str
    series_key: tuple[str, ...]
    origin_target_start_index: int
    origin_timestamp: str | None
    expected_job_id: str
    request: ForecastRequest = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        for label, value in (
            ("cell_id", self.cell_id),
            ("benchmark_case_id", self.benchmark_case_id),
            ("benchmark_case_fingerprint", self.benchmark_case_fingerprint),
            ("sut_id", self.sut_id),
            ("sut_fingerprint", self.sut_fingerprint),
            ("task_fingerprint", self.task_fingerprint),
            ("request_fingerprint", self.request_fingerprint),
            ("model_route_fingerprint", self.model_route_fingerprint),
            ("runtime_policy_fingerprint", self.runtime_policy_fingerprint),
            ("expected_job_id", self.expected_job_id),
        ):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{label} must be a non-empty string.")
        for label in (
            "cell_id",
            "benchmark_case_fingerprint",
            "sut_fingerprint",
            "request_fingerprint",
            "model_route_fingerprint",
            "runtime_policy_fingerprint",
            "expected_job_id",
        ):
            _validate_sha256(getattr(self, label), label=label)
        if type(self.repetition_id) is not int or self.repetition_id < 1:
            raise ValueError("repetition_id must be a positive integer.")
        if not isinstance(self.request, ForecastRequest):
            raise TypeError("request must be a ForecastRequest.")
        if forecast_request_fingerprint(self.request) != self.request_fingerprint:
            raise ValueError("experiment cell request_fingerprint does not match request.")
        if self.request.task_fingerprint != self.task_fingerprint:
            raise ValueError("experiment cell task_fingerprint does not match request.")
        if tuple(str(value) for value in self.request.series_key) != self.series_key:
            raise ValueError("experiment cell series_key does not match request.")
        if self.request.origin.target_start_index != self.origin_target_start_index:
            raise ValueError("experiment cell origin index does not match request.")
        if self.request.origin.timestamp != self.origin_timestamp:
            raise ValueError("experiment cell origin timestamp does not match request.")

    def identity_payload(self) -> dict[str, Any]:
        return {
            "benchmark_case_id": self.benchmark_case_id,
            "benchmark_case_fingerprint": self.benchmark_case_fingerprint,
            "sut_id": self.sut_id,
            "sut_fingerprint": self.sut_fingerprint,
            "repetition_id": self.repetition_id,
            "task_fingerprint": self.task_fingerprint,
            "request_fingerprint": self.request_fingerprint,
            "model_route_fingerprint": self.model_route_fingerprint,
            "runtime_policy_fingerprint": self.runtime_policy_fingerprint,
            "series_key": list(self.series_key),
            "origin_target_start_index": self.origin_target_start_index,
            "origin_timestamp": self.origin_timestamp,
            "expected_job_id": self.expected_job_id,
        }


@dataclass(frozen=True)
class ExperimentPlan:
    """Immutable expected experiment matrix materialized before execution."""

    experiment: ExperimentSpec
    cells: tuple[ExperimentCell, ...]
    plan_fingerprint: str = field(init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.experiment, ExperimentSpec):
            raise TypeError("experiment must be an ExperimentSpec.")
        if not isinstance(self.cells, tuple) or not self.cells:
            raise ValueError("cells must be a non-empty tuple.")
        if not all(isinstance(cell, ExperimentCell) for cell in self.cells):
            raise TypeError("cells must contain only ExperimentCell objects.")

        case_by_id = {
            case.case_id: case for case in self.experiment.benchmark.cases
        }
        case_fingerprints = {
            case_id: case.fingerprint() for case_id, case in case_by_id.items()
        }
        plan_request_fingerprints = {
            case_id: set(case.request_fingerprints)
            for case_id, case in case_by_id.items()
            if case.is_request_plan_native
        }
        sut_by_id = {sut.sut_id: sut for sut in self.experiment.suts}
        for cell in self.cells:
            case = case_by_id.get(cell.benchmark_case_id)
            if case is None:
                raise ValueError(
                    f"experiment cell references unknown benchmark case {cell.benchmark_case_id!r}."
                )
            sut = sut_by_id.get(cell.sut_id)
            if sut is None:
                raise ValueError(
                    f"experiment cell references unknown SUT {cell.sut_id!r}."
                )
            case_fingerprint = case_fingerprints[case.case_id]
            if cell.benchmark_case_fingerprint != case_fingerprint:
                raise ValueError("experiment cell benchmark-case identity mismatch.")
            if cell.sut_fingerprint != sut.fingerprint():
                raise ValueError("experiment cell SUT identity mismatch.")
            if case.request_plan is None:
                if case.task is None:
                    raise RuntimeError("legacy benchmark case lost its task.")
                if cell.task_fingerprint != case.task.fingerprint():
                    raise ValueError("experiment cell task identity mismatch.")
            elif cell.request_fingerprint not in plan_request_fingerprints[case.case_id]:
                raise ValueError(
                    "experiment cell request is outside benchmark request-plan denominator."
                )
            if cell.model_route_fingerprint != sut.model_route.fingerprint():
                raise ValueError("experiment cell model-route identity mismatch.")
            if cell.runtime_policy_fingerprint != sut.runtime_policy.fingerprint():
                raise ValueError("experiment cell runtime-policy identity mismatch.")
            if cell.repetition_id > self.experiment.repetitions:
                raise ValueError("experiment cell repetition exceeds experiment policy.")

            expected_job = ForecastJob(
                run_id="v0.12-plan-verify",
                request=cell.request,
                model_route=sut.model_route,
                runtime_policy=sut.runtime_policy,
            )
            if cell.expected_job_id != expected_job.job_id:
                raise ValueError("experiment cell expected_job_id does not self-verify.")
            expected_cell_id = _fingerprint(
                _cell_identity_payload(
                    benchmark_case_fingerprint=case_fingerprint,
                    sut_fingerprint=sut.fingerprint(),
                    repetition_id=cell.repetition_id,
                    request_fingerprint=expected_job.request_fingerprint,
                    expected_job_id=expected_job.job_id,
                )
            )
            if cell.cell_id != expected_cell_id:
                raise ValueError("experiment cell cell_id does not self-verify.")

        cell_ids = [cell.cell_id for cell in self.cells]
        if len(cell_ids) != len(set(cell_ids)):
            raise ValueError("experiment cell identities must be unique.")
        object.__setattr__(self, "cells", tuple(sorted(self.cells, key=lambda cell: cell.cell_id)))
        object.__setattr__(self, "plan_fingerprint", self.compute_fingerprint())

    @property
    def benchmark_fingerprint(self) -> str:
        return self.experiment.benchmark.fingerprint()

    @property
    def experiment_fingerprint(self) -> str:
        return self.experiment.fingerprint()

    def identity_payload(self) -> dict[str, Any]:
        return {
            "benchmark_fingerprint": self.benchmark_fingerprint,
            "experiment_fingerprint": self.experiment_fingerprint,
            "cells": [cell.identity_payload() for cell in self.cells],
        }

    def compute_fingerprint(self) -> str:
        return _fingerprint(self.identity_payload())

    def cell_by_id(self, cell_id: str) -> ExperimentCell:
        for cell in self.cells:
            if cell.cell_id == cell_id:
                return cell
        raise KeyError(cell_id)


def materialize_experiment_plan(
    experiment: ExperimentSpec,
    datasets_by_case_id: dict[str, ForecastDataset],
) -> ExperimentPlan:
    """Materialize the complete expected request/job matrix before execution."""

    if not isinstance(experiment, ExperimentSpec):
        raise TypeError("experiment must be an ExperimentSpec.")
    expected_dataset_case_ids = {
        case.case_id
        for case in experiment.benchmark.cases
        if not case.is_request_plan_native
    }
    if set(datasets_by_case_id) != expected_dataset_case_ids:
        raise ValueError(
            "datasets_by_case_id must exactly cover legacy benchmark cases; "
            f"expected={sorted(expected_dataset_case_ids)}, "
            f"got={sorted(datasets_by_case_id)}."
        )

    cells: list[ExperimentCell] = []
    for case in experiment.benchmark.cases:
        if case.request_plan is not None:
            request_plan = case.request_plan
        else:
            if case.task is None or case.protocol is None:
                raise RuntimeError("legacy benchmark case lost task/protocol materialization inputs.")
            dataset = datasets_by_case_id[case.case_id]
            if not isinstance(dataset, ForecastDataset):
                raise TypeError("datasets_by_case_id values must be ForecastDataset objects.")
            request_plan = materialize_request_plan(dataset, case.task, case.protocol)
        if request_plan.protocol_fingerprint != case.protocol_fingerprint:
            raise RuntimeError("materialized request plan protocol identity mismatch.")

        case_fingerprint = case.fingerprint()
        for request in request_plan.requests:
            for sut in experiment.suts:
                job = ForecastJob(
                    run_id="v0.12-plan",
                    request=request,
                    model_route=sut.model_route,
                    runtime_policy=sut.runtime_policy,
                )
                sut_fingerprint = sut.fingerprint()
                for repetition_id in range(1, experiment.repetitions + 1):
                    cell_id = _fingerprint(
                        _cell_identity_payload(
                            benchmark_case_fingerprint=case_fingerprint,
                            sut_fingerprint=sut_fingerprint,
                            repetition_id=repetition_id,
                            request_fingerprint=job.request_fingerprint,
                            expected_job_id=job.job_id,
                        )
                    )
                    cells.append(
                        ExperimentCell(
                            cell_id=cell_id,
                            benchmark_case_id=case.case_id,
                            benchmark_case_fingerprint=case_fingerprint,
                            sut_id=sut.sut_id,
                            sut_fingerprint=sut_fingerprint,
                            repetition_id=repetition_id,
                            task_fingerprint=request.task_fingerprint,
                            request_fingerprint=job.request_fingerprint,
                            model_route_fingerprint=sut.model_route.fingerprint(),
                            runtime_policy_fingerprint=sut.runtime_policy.fingerprint(),
                            series_key=tuple(str(value) for value in request.series_key),
                            origin_target_start_index=request.origin.target_start_index,
                            origin_timestamp=request.origin.timestamp,
                            expected_job_id=job.job_id,
                            request=request,
                        )
                    )

    return ExperimentPlan(experiment=experiment, cells=tuple(cells))
