# Backend Environment Profiles

Backend dependencies are isolated because their package requirements do not
currently form one supported environment. The files under `constraints/` are
recorded compatibility profiles and installation anchors. They are not, by
themselves, evidence that the current commit can install and run a checkpoint.

## Recorded profiles

| Route | Python | Constraint profile | Evidence required |
|---|---:|---|---|
| `chronos2` | 3.11 recommended | `constraints/chronos2.txt` | real package import + checkpoint smoke + optional clean-env reproduction |
| `chronos2_direct` | >=3.11 | `constraints/chronos2_direct.txt` | real package import + checkpoint smoke + optional clean-env reproduction |
| `timesfm` | 3.11 recommended | `constraints/timesfm25.txt` | torch/accelerate versions must be captured by the run manifest |
| `moirai2` | 3.11 recommended | `constraints/moirai2.txt` | real package import + checkpoint smoke + optional clean-env reproduction |
| `toto2` | >=3.12 | `constraints/toto2.txt` | pinned source commit + checkpoint smoke; float32 only in current contract |

A combined install is not supported. Create one environment per row.

Route metadata is centralized in [adapters/routes.py](../src/tsfm_lab/adapters/routes.py).
New study runs record each selected route's observed distributions and available
reference-profile hashes in `run.json.repository.model_routes`. Missing packages
or installed-wheel profile files are explicit nulls. This record does not assert
the reference profile was used or a checkpoint was verified; see [model extension](model_extension.md).

## Standard environment procedure

```bash
python -m venv .venv-<backend>
source .venv-<backend>/bin/activate
python -m pip install -U pip setuptools wheel
python -m pip install -e .
python -m pip install -r constraints/<backend>.txt
python -m pip check
python scripts/check_backend_env.py --backend <backend>
```

`check_backend_env.py` verifies real imports and compatibility-profile guards.
It still does not load a checkpoint. Follow it with:

```bash
python scripts/run_backend_smoke.py --model <backend> ... --clean-environment
```

Complete commands and acceptance rules are in
[`REAL_BACKEND_VERIFICATION.md`](REAL_BACKEND_VERIFICATION.md).

## Route-specific runtime assumptions

### Chronos-2 AutoGluon and Moirai2

Both routes construct a regular time index and therefore require an explicit
pandas-compatible frequency:

```text
freq="h"
freq="D"
freq="15min"
```

There is no implicit hourly default.

### TimesFM

The recorded profile pins Transformers but does not yet freeze a proven
Torch/Accelerate pair. A real evidence manifest must record the installed
versions and loading-integrity fields before the environment is accepted.

### Toto2

- Python 3.12 or newer is required by the current profile.
- The source commit is pinned in `constraints/toto2.txt`.
- `context_alignment_policy="strict"` is the default.
- `trim_left` must be explicitly requested and records dropped rows.
- Only `dtype="float32"` is currently supported by the harness.
- Missing-value mode is fixed to false because the public context contract
  rejects NaN and Inf.

### Chronos2 direct

For target-only matrix compatibility the route can call:

```text
Chronos2Pipeline.predict_quantiles(inputs=[X.T.copy()])
```

The canonical `forecast_request` path builds native target/past/future inputs and
visibility masks. Its bounded real Chronos2 evidence is documented in
[native closure](chronos2_native_closure.md). Static features and joint multi-series
inference remain unsupported; other routes are not covered by that validation.

## What belongs in Git

Commit:

- constraint profiles;
- adapter/runtime code;
- reviewed JSON manifests under `evidence/accepted/`;
- generated synthetic summary.

Do not commit:

- checkpoints or model caches;
- virtual environments;
- transient manifests under `evidence/runs/`;
- local `results/runs/` output;
- edited JSON that was not produced by a real execution.
