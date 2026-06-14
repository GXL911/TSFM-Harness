# Release Checklist

Run these before creating a tag or release archive.

## Core checks

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
python scripts/inspect_backend_modes.py
python -m pip install -e ".[dev]"
pytest
ruff check .
```

Confirm `collect_results.py` leaves no stale summary diff.
Confirm `inspect_backend_modes.py` matches the intended backend input modes.

## Repository hygiene

Confirm the release contains:

```text
.gitignore
LICENSE
.github/workflows/ci.yml
constraints/
src/tsfm_lab/core/contracts.py
src/tsfm_lab/adapters/_common.py
src/tsfm_lab/benchmark/reference.py
```

## Backend checks

Run each block in the corresponding backend environment.

### Chronos-2

```bash
python -m pip check
python scripts/check_backend_env.py --backend chronos2
python examples/00_quickstart_chronos2.py
python scripts/run_fake_holdout.py --model chronos2 --T 600 --F 6 --H 48 --seed 42
```

### Chronos2 Direct

```bash
python -m pip check
python scripts/check_backend_env.py --backend chronos2_direct
python scripts/backend_diagnostics/check_chronos2_direct.py
python examples/05_quickstart_chronos2_direct.py
python scripts/run_fake_holdout.py --model chronos2_direct --T 600 --F 6 --H 48 --seed 42
```

### TimesFM 2.5

```bash
python -m pip check
python scripts/check_backend_env.py --backend timesfm
python scripts/backend_diagnostics/check_timesfm_transformers.py
python examples/02_quickstart_timesfm.py
python scripts/run_fake_holdout.py --model timesfm --T 600 --F 6 --H 48 --seed 42
```

### Moirai2

```bash
python -m pip check
python scripts/check_backend_env.py --backend moirai2
python scripts/backend_diagnostics/check_moirai2_uni2ts.py
python examples/03_quickstart_moirai2.py
python scripts/run_fake_holdout.py --model moirai2 --T 600 --F 6 --H 48 --seed 42
```

### Toto2

```bash
python -m pip check
python scripts/check_backend_env.py --backend toto2
python scripts/backend_diagnostics/check_toto2.py
python examples/04_quickstart_toto2.py
python scripts/run_fake_holdout.py --model toto2 --T 600 --F 6 --H 48 --seed 42
```

## Reference registry

If a metric changes intentionally, update:

```text
results/fake_holdout_reference.json
results/*_fake_holdout.md
results/summary_fake_holdout.md
docs/envs.md
```

Every reference result must include `adapter_input_mode`, `model_family_capabilities`, and `point_forecast_source`. The validator also checks committed `results/*.md` metrics and optional `results/runs/*.json` artifacts when those run artifacts are present.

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
