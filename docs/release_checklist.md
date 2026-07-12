# Release Checklist

Run these before creating a tag or release archive.

## Core checks

```bash
python -m pip install -e ".[dev]"
python scripts/collect_results.py
python scripts/validate_reference_results.py
python scripts/validate_evidence.py
python scripts/inspect_backend_modes.py
pytest -q
ruff check .
git diff --check
```

Confirm `collect_results.py` leaves no stale summary diff. Confirm every
committed accepted runtime manifest passes `validate_evidence.py`. Real-backend
claims must cite an accepted manifest rather than synthetic diagnostic JSON.

## Repository hygiene

Confirm the release contains the public contracts, adapters, generated
synthetic summary, evidence schema, constraint profiles, and both CI workflows.
Do not include virtual environments, model caches, `results/runs/`, or
`evidence/runs/`.

## Synthetic diagnostic registry

If a synthetic diagnostic metric changes intentionally, update only the
machine-readable source and regenerate its view:

```text
results/fake_holdout_reference.json
results/summary_fake_holdout.md
```

Every reference row must include `forecast_semantics` and `point_kind`.
`validate_reference_results.py` checks JSON schema, metric ranges, enum values,
and deterministic summary freshness. It does not parse prose, inspect runtime
manifests, or prove checkpoint reproducibility.

## Real backend checks

Run each route in its own fresh environment by following
[`REAL_BACKEND_VERIFICATION.md`](REAL_BACKEND_VERIFICATION.md). The minimum
accepted sequence is:

```bash
python -m pip check
python scripts/check_backend_env.py --backend <backend>
python scripts/run_backend_smoke.py --model <backend> <route-args> --clean-environment
```

Review the generated JSON before copying it from `evidence/runs/` to
`evidence/accepted/`. Never edit a failed artifact into a passing artifact.
For a release that claims a backend works, require at least:

- `real_package_import=passed`;
- `checkpoint_smoke=passed`;
- the intended repository commit and model ID;
- finite `[H,F]` and `[Q,H,F]` outputs;
- route semantics matching the implementation.

`real_data_protocol` remains a separate evidence level and must not be inferred
from a checkpoint smoke.

## Archive

Preferred clean archive path when working from a copied folder or uploaded zip:

```bash
python scripts/make_release_zip.py --output ../benchmark_vX.Y.Z.zip
```

Git-based alternative after tagging:

```bash
git tag vX.Y.Z
git archive --format=zip --output benchmark_vX.Y.Z.zip vX.Y.Z
```
