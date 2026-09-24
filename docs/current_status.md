# Current Repository Status

This file is the authoritative human-readable delivery status for TSFM-Harness.

Historical V0.x design/freeze documents preserve the architecture boundary that was true when each phase closed. They should not be used to infer the current V1.0 station.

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
A7   Rolling-Origin Benchmark         OPEN
```

A7 must remain OPEN until ordinary committed source, committed evidence, exact reproduction, and CI jointly support closure.

```text
Claimed capability
<= committed source
<= reproducible evidence
<= CI-validated closure
```

Development work, local materialization, staging payloads, or a previously successful ad-hoc run do not by themselves change this status.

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
