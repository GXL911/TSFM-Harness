# Accepted runtime evidence

This directory is reserved for reviewed, machine-readable manifests produced by
`scripts/run_backend_smoke.py` in real backend environments.

No manifest should be committed merely because mock/unit tests pass. Before
acceptance, confirm that the artifact records a real package import and a real
checkpoint inference. `clean_environment_reproduction=passed` is allowed only
when the run occurred in a newly created environment from the committed
constraint profile.
