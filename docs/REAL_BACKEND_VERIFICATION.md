# Real Backend and Checkpoint Verification

## Goal

Use this procedure after the repository refactor is complete. It turns backend
claims into machine-readable evidence without confusing unit tests, historical
environment notes, and real checkpoint execution.

A successful unit test proves converter/control-flow behavior. It does **not**
prove that the current package version can import, download a checkpoint, or
execute inference.

## Evidence levels

Each manifest records independent checks:

| Check | Meaning |
|---|---|
| `real_package_import` | The actual installed backend package passed `check_backend_env.py`. |
| `checkpoint_smoke` | The actual model/checkpoint completed one minimal forecast. |
| `clean_environment_reproduction` | The run occurred in a newly created environment installed from the committed constraint profile. |
| `real_data_protocol` | A separate real-data evaluation protocol was run; current smoke commands leave this `not_run`. |

Do not collapse these into one broad word such as `validated`.

## General agent procedure

For each backend:

1. Start from a clean repository checkout at the commit being tested.
2. Create a new dedicated environment with the Python version shown below.
3. Install the core package and exactly one backend constraint file.
4. Run `python -m pip check`.
5. Run `python scripts/check_backend_env.py --backend <name>`.
6. Run `scripts/run_backend_smoke.py` with `--clean-environment`.
7. Inspect the JSON. Confirm repository commit, package versions, model ID,
   input/output shapes, finite values, point kind, and forecast semantics.
8. Copy a reviewed passing manifest from `evidence/runs/` to
   `evidence/accepted/`; do not commit downloaded weights or caches.
9. Run `python scripts/validate_evidence.py` and the full core test suite.

If a backend fails, keep the failed manifest outside `evidence/accepted/`, fix
or document the issue, and rerun. Never edit a failed JSON into a passing JSON.

## Backend commands

### Chronos-2 AutoGluon route

```bash
python -m venv .venv-chronos2
source .venv-chronos2/bin/activate
python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/chronos2.txt
python -m pip check
python scripts/check_backend_env.py --backend chronos2
python scripts/run_backend_smoke.py \
  --model chronos2 \
  --frequency h \
  --context-length 64 --features 2 --horizon 4 \
  --clean-environment
```

Verify that the current route remains `feature_as_item` and
`shared_model_independent`.

### Chronos2 direct route

```bash
python -m venv .venv-chronos2-direct
source .venv-chronos2-direct/bin/activate
python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/chronos2_direct.txt
python -m pip check
python scripts/check_backend_env.py --backend chronos2_direct
python scripts/run_backend_smoke.py \
  --model chronos2_direct \
  --device cpu \
  --context-length 64 --features 2 --horizon 4 \
  --clean-environment
```

Confirm raw feature/horizon/quantile channel order in response metadata and that
`point_kind=q0.5_median` matches the q=0.5 slice.

### TimesFM 2.5 Transformers route

```bash
python -m venv .venv-timesfm
source .venv-timesfm/bin/activate
python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/timesfm25.txt
python -m pip check
python scripts/check_backend_env.py --backend timesfm
python scripts/run_backend_smoke.py \
  --model timesfm \
  --device cpu --dtype float32 \
  --context-length 64 --features 2 --horizon 4 \
  --clean-environment
```

Confirm the loaded class is `TimesFm2_5ModelForPrediction`, loading mismatch
lists are empty, and the quantile channel offset is unambiguous.

### Moirai2 Uni2TS/GluonTS route

```bash
python -m venv .venv-moirai2
source .venv-moirai2/bin/activate
python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/moirai2.txt
python -m pip check
python scripts/check_backend_env.py --backend moirai2
python scripts/run_backend_smoke.py \
  --model moirai2 \
  --frequency h \
  --context-length 64 --features 2 --horizon 4 \
  --clean-environment
```

Confirm exactly one forecast object is returned per input feature and the point
forecast is the q=0.5 median.

### Toto2

Use Python 3.12 and keep the context patch-aligned for the first smoke.

```bash
python3.12 -m venv .venv-toto2
source .venv-toto2/bin/activate
python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/toto2.txt
python -m pip check
python scripts/check_backend_env.py --backend toto2
python scripts/run_backend_smoke.py \
  --model toto2 \
  --device cpu --dtype float32 \
  --context-length 64 --features 2 --horizon 4 \
  --toto2-context-alignment-policy strict \
  --clean-environment
```

Before expanding support, use real runs to answer these unresolved questions:

- Does the upstream model require all-zero `series_ids` for one multivariate
  item, or a different ID convention?
- Which device/dtype combinations actually keep model parameters and input
  tensors compatible?
- Is the model quantile-knot order stable for the pinned checkpoint?
- Does non-aligned context trimming change results in a way that should be
  forbidden in benchmark comparisons?

Do not enable `float16`, `bfloat16`, or public missing-value mode solely from a
mock test.

## Acceptance review

A manifest may enter `evidence/accepted/` only when:

- `status=passed`;
- `real_package_import=passed`;
- `checkpoint_smoke=passed`;
- the repository commit is the intended commit;
- the working tree was clean or the dirty state is explicitly justified;
- output shapes match `[H,F]` and `[Q,H,F]`;
- outputs are finite;
- package versions and model ID are present;
- semantic fields match the implemented route;
- `clean_environment_reproduction=passed` only for a newly created environment.

After accepting artifacts:

```bash
PYTHONPATH=src pytest -q
PYTHONPATH=src python scripts/validate_reference_results.py
PYTHONPATH=src python scripts/validate_evidence.py
git diff --check
```
