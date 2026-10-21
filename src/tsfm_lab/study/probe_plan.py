"""Freeze seven information-contract probes separately from scored windows."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace

import numpy as np

from tsfm_lab._internal.canonical import fingerprint_json
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.codec import forecast_request_fingerprint, forecast_request_to_dict
from tsfm_lab.runtime.job import ForecastJob, ModelRoute
from tsfm_lab.tasks.availability import InformationAvailabilityContract
from tsfm_lab.tasks.spec import ForecastTaskSpec

PROBE_CHECK_POLICIES = ("strict_v1", "contract_v2")
_V2_RULES = {
    "hidden_masked_values": "require_equal",
    "point_only": "require_empty_quantile_axis",
    "future_counterfactual": "observe",
    "target_permutation": "observe",
}


@dataclass(frozen=True)
class ProbeCase:
    label: str
    task: ForecastTaskSpec
    request: ForecastRequest


@dataclass(frozen=True)
class ProbeSuite:
    probe_id: str
    route: ModelRoute
    seed_fingerprint: str
    cases: tuple[ProbeCase, ...]
    check_policy: str = "strict_v1"

    def __post_init__(self):
        if self.check_policy not in PROBE_CHECK_POLICIES:
            raise ValueError(f"unknown probe check_policy: {self.check_policy!r}.")

    @property
    def run_id(self):
        return "probe-" + self.probe_id

    def identity_payload(self):
        payload = {
            "schema_version": 1,
            "probe_id": self.probe_id,
            "route": self.route.to_dict(),
            "seed_request_fingerprint": self.seed_fingerprint,
            "scope": "mechanism only; no accuracy scoring or multi-series claim",
            "tolerances": {"sensitivity_min": 1e-6, "rtol": 1e-5, "atol": 1e-5},
            "cases": [
                {
                    "label": c.label,
                    "task": c.task.to_dict(),
                    "request_fingerprint": forecast_request_fingerprint(c.request),
                    "job_id": ForecastJob(self.run_id, c.request, self.route).job_id,
                }
                for c in self.cases
            ],
        }
        if self.check_policy != "strict_v1":
            payload.update(schema_version=2, check_policy=self.check_policy, rules=dict(_V2_RULES))
        return payload

    def fingerprint(self):
        return fingerprint_json(self.identity_payload())


def build_probe_suite(compiled, raw):
    candidates = [
        r for r in compiled.requests[raw["case_id"]] if r.origin.target_start_index == raw["origin"]
    ]
    if len(candidates) != 1:
        raise ValueError("information probes currently require a single-series seed.")
    seed = candidates[0]
    parent = compiled.tasks[raw["case_id"]]
    route = next(
        p.experiment.suts[0].model_route
        for p in compiled.plans
        if p.experiment.suts[0].sut_id == raw["model_key"]
    )
    base = deepcopy(seed)
    changed = deepcopy(base)
    changed.future_known.iloc[:, :] = np.roll(
        changed.future_known.to_numpy(), raw["future_shift_steps"], axis=0
    )
    masked = deepcopy(base)
    feature, steps = raw["feature"], raw["mask_last_steps"]
    masked.history_available.loc[masked.history.index[-steps:], feature] = False
    masked.history.loc[masked.history.index[-steps:], feature] = np.nan
    hidden = deepcopy(masked)
    hidden.history.loc[hidden.history.index[-steps:], feature] = 1e9
    promoted = deepcopy(base)
    promoted.target_columns += (feature,)
    promoted.past_covariates = tuple(k for k in promoted.past_covariates if k != feature)
    reordered = deepcopy(promoted)
    reordered.target_columns = tuple(reversed(promoted.target_columns))
    variants = (
        ("original_future", base),
        ("counterfactual_future", changed),
        ("masked_nan", masked),
        ("masked_hidden_finite", hidden),
        ("point_only", replace(base, quantiles=())),
        ("target_original", promoted),
        ("target_permuted", reordered),
    )
    cases = []
    for label, request in variants:
        columns = list(request.target_columns + request.past_covariates + request.future_covariates)
        request.history = request.history[columns]
        request.history_available = request.history_available[columns]
        revision = parent.dataset.data_revision
        if label == "counterfactual_future":
            revision = "counterfactual:" + fingerprint_json(
                {
                    k: v
                    for k, v in forecast_request_to_dict(request).items()
                    if k != "task_fingerprint"
                }
            )
        spec = replace(
            parent.dataset,
            target_columns=request.target_columns,
            past_covariates=request.past_covariates,
            future_covariates=request.future_covariates,
            data_revision=revision,
        )
        lags = {r.feature: r.publication_lag_steps for r in parent.availability.rules}
        if label.startswith("masked_"):
            lags[feature] = max(lags[feature], steps)
        availability = InformationAvailabilityContract(
            tuple(
                replace(
                    parent.availability.rule_for(r.feature),
                    kind=r.kind,
                    publication_lag_steps=lags[r.feature],
                )
                for r in spec.default_availability_contract().rules
            )
        )
        task = replace(
            parent,
            task_id=raw["probe_id"] + "." + label,
            dataset=spec,
            quantiles=request.quantiles,
            availability=availability,
        )
        request.task_fingerprint = task.fingerprint()
        request.__post_init__()
        cases.append(ProbeCase(label, task, request))
    return ProbeSuite(
        raw["probe_id"],
        route,
        forecast_request_fingerprint(seed),
        tuple(cases),
        check_policy=raw.get("check_policy", "strict_v1"),
    )


def probe_checks(suite, forecasts):
    original, changed = forecasts["original_future"], forecasts["counterfactual_future"]
    delta = float(np.max(np.abs(original.point - changed.point)))
    if suite.check_policy == "strict_v1" and delta <= 1e-6:
        raise ValueError("counterfactual future inputs did not change real predictions.")
    a, b = forecasts["masked_nan"], forecasts["masked_hidden_finite"]
    np.testing.assert_array_equal(a.point, b.point)
    np.testing.assert_array_equal(a.quantiles, b.quantiles)
    if "backend_input_sha256" in a.metadata and a.metadata[
        "backend_input_sha256"
    ] != b.metadata.get("backend_input_sha256"):
        raise ValueError("hidden masked values altered backend input.")
    a, b = forecasts["target_original"], forecasts["target_permuted"]
    if suite.check_policy == "strict_v1":
        np.testing.assert_allclose(a.point, b.point[:, ::-1], rtol=1e-5, atol=1e-5)
        np.testing.assert_allclose(a.quantiles, b.quantiles[:, :, ::-1], rtol=1e-5, atol=1e-5)
    point_request = next(c.request for c in suite.cases if c.label == "point_only")
    if forecasts["point_only"].quantiles.shape != (0, point_request.horizon, 1):
        raise ValueError("point-only probe has an invalid quantile axis.")
    result = {
        "future_counterfactual_max_abs_point_change": delta,
        "mask_hidden_values_invariant": True,
        "point_only_passed": True,
        "target_permutation_max_abs_difference": float(np.max(np.abs(a.point - b.point[:, ::-1]))),
    }
    if suite.check_policy == "contract_v2":
        result.update(
            check_policy=suite.check_policy,
            rules=dict(_V2_RULES),
            observations={
                "future_sensitive_at_declared_threshold": delta > 1e-6,
                "target_permutation_equivariant_at_declared_tolerance": bool(
                    np.allclose(a.point, b.point[:, ::-1], rtol=1e-5, atol=1e-5)
                    and np.allclose(a.quantiles, b.quantiles[:, :, ::-1], rtol=1e-5, atol=1e-5)
                ),
            },
        )
    return result
