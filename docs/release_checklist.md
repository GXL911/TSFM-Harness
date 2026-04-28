# Release Checklist

Use this checklist before creating a release tag or clean archive.

## Core Checks

Run in the core development environment:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
pytest
ruff check .
```

## Chronos-2 Backend Checks

Run in the Chronos-2 environment:

```bash
python -m pip check
python scripts/check_backend_env.py --backend chronos2
python examples/00_quickstart_chronos2.py
python scripts/run_fake_holdout.py --model chronos2 --T 600 --F 6 --H 48 --seed 42
```

## TimesFM 2.5 Backend Checks

Run in the TimesFM 2.5 environment:

```bash
python -m pip check
python scripts/check_backend_env.py --backend timesfm
python scripts/spikes/check_timesfm_transformers.py
python examples/02_quickstart_timesfm.py
python scripts/run_fake_holdout.py --model timesfm --T 600 --F 6 --H 48 --seed 42
```

## Moirai2 Backend Checks

Run in the Moirai2 environment:

```bash
python -m pip check
python scripts/check_backend_env.py --backend moirai2
python scripts/spikes/check_moirai2_uni2ts.py
python examples/03_quickstart_moirai2.py
python scripts/run_fake_holdout.py --model moirai2 --T 600 --F 6 --H 48 --seed 42
```

## Reference Results

After backend checks, ensure the frozen reference registry and generated summary
are current:

```bash
python scripts/collect_results.py
python scripts/validate_reference_results.py
```

If a metric changes intentionally, update:

```text
results/fake_holdout_reference.json
results/*_fake_holdout.md
results/summary_fake_holdout.md
docs/envs.md
```

## Archive

Create clean release archives from git tags:

```bash
git tag vX.Y.Z
git archive --format=zip --output benchmark_vX.Y.Z.zip vX.Y.Z
```

