# G4 — RequestPlan-Native Benchmark Execution

Status: **SOURCE-MATERIALIZED; LOCAL VALIDATION PENDING**

G4 closes one narrow control-plane gap needed by the electricity A7 line:

```text
Domain compiler
    -> canonical ForecastRequest objects
    -> ForecastRequestPlan
    -> BenchmarkCaseSpec
    -> ExperimentPlan
    -> ForecastJob
```

The generic forecasting core already permits a `ForecastRequestPlan` to contain requests with different task fingerprints. G4 makes the benchmark layer consume that denominator directly instead of forcing every benchmark case back through one fixed `ForecastTaskSpec + ForecastOriginProtocol` pair.

## Source modes

A benchmark case has exactly one authoritative request source.

Legacy mode remains unchanged:

```text
ForecastTaskSpec + ForecastOriginProtocol
    -> materialize_request_plan(...)
```

Plan-native mode is new:

```text
precompiled ForecastRequestPlan
    -> direct benchmark admission
```

The two modes are mutually exclusive. A plan-native case must not also declare `task` or `protocol`.

## Identity invariants

Legacy case identity is intentionally byte-semantic compatible with the pre-G4 payload. G4 does not add a mode tag or a `request_plan` field to legacy identities.

Plan-native identity binds:

- canonical protocol payload and protocol fingerprint;
- exact request count;
- the sorted set of exact `ForecastRequest` fingerprints;
- evaluation-plan identity and required/optional metric classification.

Request membership is semantic truth; request ordering is not. Duplicate semantic requests are rejected rather than being interpreted as implicit weighting. Repetition remains owned by `ExperimentSpec.repetitions`.

Request fingerprints are materialized once when the plan-native case is admitted. Experiment planning and verification reuse cached denominator identity so A7-scale plans do not repeatedly hash every request for every experiment cell.

## Dataset admission

`datasets_by_case_id` now exactly covers only legacy cases. A plan-native case already carries the complete model-visible request denominator and therefore does not require a dataset merely to re-materialize requests.

Mixed benchmarks are legal:

```text
legacy case      -> dataset required
plan-native case -> dataset not required
```

## Variable physical-day geometry

G4 does not teach the generic benchmark layer electricity or DST semantics. The electricity compiler remains the domain owner of physical delivery-day geometry.

The integration probe compiles three `Europe/Berlin` hourly delivery days and passes the resulting canonical requests through one plan-native benchmark case:

```text
spring DST day -> horizon 23
normal day     -> horizon 24
autumn DST day -> horizon 25
```

The benchmark must preserve those horizons and their distinct task fingerprints without padding, truncating, or normalizing them to a fixed 24-hour task.

The same seam is intended to admit the A7 M15 geometry of 92/96/100 MTUs without adding electricity-specific logic to `tsfm_lab.benchmark`.

## Non-goals

G4 does not implement:

- the full A7 945-origin experiment;
- A7 metric aggregation or DST slices;
- duration-weighted cross-regime aggregation;
- new adapter capabilities;
- FEV/GIFT semantic repairs;
- real-backend checkpoint verification.

## Local closure gate

Hosted GitHub Actions are not required for G4 closure. The repository CI intentionally does not run on feature-branch pushes, and the current `main` branch has no required status-check protection. With hosted quota exhausted, local clean-environment validation is the authoritative closure evidence for this station.

Required local gates:

```text
python -m pytest -q tests/test_request_plan_benchmark.py --basetemp="$PWD\.pytest-tmp"
python -m pytest -q tests/test_benchmark_control_plane.py tests/test_benchmark_plan_integrity.py tests/test_general_forecasting_protocol.py tests/test_electricity_compile.py --basetemp="$PWD\.pytest-tmp"
python -m pytest -q --basetemp="$PWD\.pytest-tmp"
ruff check .
git diff --check
python scripts/validate_reference_results.py
python scripts/validate_evidence.py
python scripts/validate_electricity_evidence.py
git status --short
```

G4 becomes **CLOSED** only after these gates pass in the local clean environment.
