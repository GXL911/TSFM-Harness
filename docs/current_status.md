# Current Repository Status

This file is the authoritative human-readable delivery status for TSFM-Harness.

Historical V0.x design/freeze documents preserve the architecture boundary that was true when each phase closed. They should not be used to infer the current V1.0 station.

## Configurable research workflow increment

The current user entry includes a self-contained `tsfm-study --demo`, model-free
`--explain` plans and replay-verified `--inspect` predictions/failures. See the
[中文 project walkthrough](understand_project.md). Route descriptions are centralized,
new runs record backend-specific package/profile provenance, and new mechanism
studies can explicitly select `contract_v2`; historical strict v1 remains unchanged.
These usability/maintenance changes precede the separate research delivery below;
they do not themselves establish empirical results. Study restart is delivered in the increment below.

## A7 reconstruction and first non-energy study

The [current research round](research_round_a7_seoul.md) preserves the original
A7 protocol and supplies a complete **reconstruction v2** reference implementation.
Two independent preparations from the exact original raw SMARD files regenerated
the committed A5 freeze; both executions computed **2,835/2,835 cells**, with
byte-identical complete ledgers and summaries. The [retained A7 evidence](../evidence/electricity_a7_reconstruction_v2/README.md)
includes exact normalized tables, all forecasts and scores, duration-weighted
statistics and independent replay. This is a new execution identity; the missing
historical staging v1 implementation/ledger was not recovered. A7 is **CLOSED / GREEN
under reconstruction v2**: the [acceptance CI](https://github.com/GXL911/TSFM-Harness/actions/runs/39723005748)
passed Python 3.10/3.11/3.12 and Windows, including committed archive replay,
repository validators, lint and installed-wheel checks. The source freeze is
preserved before execution; [PR #9](https://github.com/GXL911/TSFM-Harness/pull/9)
groups source, full evidence and station documentation into one delivery.

The [Seoul Bike evidence](../evidence/research_study_seoul/README.md) now establishes
one real non-energy study: **196/196 formal cells** and **56/56 pilot cells**,
using pinned Chronos2 weights and three baselines. Both populations were fixed
before inference; the eight pilot days are included in the 28 formal days.
The first cache-misconfigured attempt retains its **24 evaluated / 32 failed**
denominator. H→F holds visible history fixed and adds future cyclic calendar;
MAE worsened from 101.2287 to 110.7230 (+9.38%), with seasonal variation.
Pretraining exposure is unknown and no significance/general mechanism is claimed.
This first non-energy increment used Chronos2. The separate second-model delivery
below extends the same study. Study restart is now implemented; ENTSO-E data research is deferred as described below.

## Second native model: TimesFM3

`timesfm3_native` now uses the pinned official TimesFM 3.0.2 forecaster with
numeric past-only/past-future covariates, joint targets, history redaction and
q0.5 median semantics. The old `timesfm` Transformers 2.5 route is preserved.
The [implementation and installation guide](timesfm3_native_research.md) records
the fixed upstream source, checkpoint/config hashes, license and CPU environment.

The [committed real evidence](../evidence/timesfm3_native_v1/README.md) retains
two exact synthetic official-API differentials, **16/16 ETTh1 accuracy cells plus
7/7 independent mechanism jobs**, and **196/196 Seoul cells** (112 model requests
and 84 baselines on the original 28 days). Both studies were fixed together and
executed from clean source commit `e7d7b6be6b3b14f9d670354f60d19ed89b26e6f6`.
All 159 executing source hashes match that commit's Git blobs; archives replay
using only core dependencies. A later packaging-only extra is documented separately.

H→F MAE worsened by **0.41% on ETTh1** and **2.13% on Seoul**; the one-hot contrast
on Seoul has a different overall direction from the earlier Chronos2 result.
These are descriptive results on fixed, previously inspected source populations,
with unknown pretraining exposure and no significance claim. Hidden-value and
point-only checks pass; future sensitivity/permutation remain declared observations.
TimesFM3 redaction feeds the official NaN interpolation, rather than a learned
missingness mask. Static features, joint multi-series and GPU execution are not
validated here. The following increment adds restart/resume and the two-zone data entry.

The [CSV study entry](research_study_entry.md) composes existing request plans, shared model sessions, durable execution and scoring into configurable studies and independently replayable reports. It retains failed/undefined metric denominators, explicit micro/window-macro aggregation, paired window differences and cold/warm costs. Its fixed ETTh1/ETTh2 study completed **144/144** cells; [archived evidence](../evidence/research_study_ett/README.md) also preserves the first offline attempt's **112 failed / 32 evaluated** denominator. Official FEV Task/window/summary differential covers 18 groups / 144 saved forecasts with maximum difference 4.44e-16, within a single-target CSV research scope. Cyclic future calendar MAE worsened on both subsets; all negative results and paired differences are retained. This increment originated in the stacked native Chronos2/study PRs. The complete source chain is consolidated by the [main convergence increment](main_convergence_2026-10-14.md); source integration does not imply A7/G4 evidence acceptance, trained-baseline closure or an official benchmark population.

## Study restart and simpler daily records

`tsfm-study --resume <directory>` continues accuracy cells, scoring, mechanism
requests and reports. Already committed predictions and saved cells are reused;
recorded execution failures keep their original attempts. A crash with a durable
forecast artifact can finish its commit; an in-flight attempt without an artifact
becomes an explicit interruption failure. Cross-process locks prevent two writers.
The [restart contract](study_resume.md) specifies the boundaries and fault tests.

New study runs omit per-file source SHA256 by default. `--record-source` enables
that optional snapshot for `--verify-source`; historical snapshots and archive
replay remain compatible. Daily CLI summaries omit the long frozen fingerprint.
Input/plan/prediction checks continue to prevent mixing unrelated facts.

## ENTSO-E: completed bounded SDAC study

The [two-zone study](../evidence/research_study_entsoe/README.md) now retains real
DE_LU/FR October 2025 raw XML, complete native PT15M and separate hourly views:
2,980 native intervals / 745 hours per zone, including 100 intervals on the DST day.
The original 599 outage and user deferral remain historical evidence. Downloads
resumed on 2026-10-23 and both zones passed strict admission and an exact upstream
parser differential. A raw connector omission initially mixed two DE-LU auction
sequences; it was corrected to the standalone client's SDAC sequence 1 semantics
before model execution. The mixed capture and its rejection are retained.

The fixed population completed **140/140 cells, zero failures**: 84 baselines and
56 real Chronos2 H/F requests. H-to-F MAE worsened by 7.74% / 8.70% for DE-LU native /
hourly views and improved by 1.69% / 4.65% for FR. This is one descriptive month,
not a significance, universal-mechanism or auction-cutoff-vintage claim. Origins,
physical horizons, zero/negative prices and all planned pairs were retained.

`tsfm-entsoe --verify-evidence evidence/research_study_entsoe` reconstructs inputs
from retained raw XML and independently replays requests, forecasts and scores,
without token, network or models. Full-source hashes remain optional; no additional
SHA256SUMS ledger is required. Current implementation details and boundaries are
in the [two-zone entry](entsoe_two_zone.md).

## Canonical architecture status

```text
V0.8   Task / Semantic Contract       FROZEN
V0.9   Protocol / Visibility Runtime  FROZEN
V0.10  Durable Execution              FROZEN
V0.11  Evaluation OS                  FROZEN
V0.12  Benchmark Control Plane        FROZEN
V0.13  Backend Runtime                FROZEN
Compression Sprint                    FROZEN
V0.14  External Benchmark Bridges     FROZEN
```

## V1.0 Electricity status

```text
A0   DE-LU Scope                      CLOSED / GREEN
A1   Market Calendar                  CLOSED / GREEN
A2   Source Contract                  CLOSED / GREEN
A2R  Raw Capture Boundary             CLOSED / GREEN
A3   SMARD Normalization              CLOSED / GREEN
A4   Information-Set Contract         CORE CLOSED
     exact point-in-time vintage      OPTIONAL ENHANCEMENT
A5   Dataset Freeze                   CLOSED / GREEN
A6   Real-Data Smoke                  CLOSED / GREEN
A7   Rolling-Origin Benchmark         CLOSED / GREEN (reconstruction v2)
```

The v2 closure is supported jointly by committed source, complete evidence,
two exact full reproductions, and green CI. It closes the original rolling-origin
baseline protocol scope; it does not recover old v1 or establish trained/native
model electricity performance, ENTSO-E coverage, or study restart/resume.

```text
Claimed capability
<= committed source
<= reproducible evidence
<= CI-validated closure
```

Development work, local materialization, staging payloads, or a previously successful ad-hoc run do not by themselves change this status.

## Native-model candidate evidence

`chronos2_direct` now has a request-native numeric covariate and visibility-mask
path. A pinned real checkpoint completed 48 ETTh1 cases with zero failures,
seven mechanism probes, and a repeated process with identical forecast bytes.
The [report](chronos2_native_closure.md) and
[committed evidence candidate](../evidence/native_chronos2_etth1/) document the
scope and the negative calendar-covariate result.

This remains candidate evidence after source integration. It does not close the
broader G4 acceptance scope or electricity A7; static features, joint
multi-series input, and full external-benchmark protocol parity remain open.

## A7 boundary

The A7 design is domain-specific because one Europe/Berlin delivery day has a variable physical horizon around DST:

```text
H60: 23 / 24 / 25 MTUs
M15: 92 / 96 / 100 MTUs
```

Therefore the generic fixed-horizon `RollingOriginProtocol` remains generic. Electricity rolling-origin logic belongs under `tsfm_lab.domains.electricity` and must compile each market decision back into the existing canonical `ForecastRequest` semantics.

See [`v1.0_a_benchmark_protocol.md`](v1.0_a_benchmark_protocol.md).

## Repository-governance rule

The default branch should represent current repository truth. Long-lived research branches may be used to close a station, but after a station is accepted the default branch and the active V1.0 line should converge rather than presenting two incompatible architectures to readers and automation.

Convergence must be history-preserving: reconcile independent commits first, validate the merged tree, then fast-forward refs. Do not force-move the default branch over unique commits.

## Documentation-truth rule

Use this file for current status.

Use:

- `README.md` for first-read usage and architecture;
- `docs/index.md` for navigation;
- V0.x design/freeze documents for historical architecture provenance;
- V1.0 A-station documents for domain evidence and closure contracts.

When a station closes, update this file and the primary navigation in the same Station commit as the closure evidence or in an immediately following documentation-truth commit.
