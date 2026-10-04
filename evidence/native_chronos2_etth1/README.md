# Real native Chronos2 ETTh1 evidence

This candidate evidence contains two genuine pinned-checkpoint CPU studies.
Each has 48 planned/evaluated jobs, zero failures, and seven separately labelled
mechanism probes. It is a bounded information-set ablation, not an official ETT,
FEV, or GIFT-Eval leaderboard.

- `summary.json`: full-precision scores, paired window differences, source pins,
  environment, probe observations, and archive checksum.
- `audit_bundle.tar.gz`: complete primary/repeat runtime, evaluation, and
  benchmark stores, plus audits and native backend smoke manifests.
- `SHA256SUMS`: checksum for the archive.
- `verification.json`: saved official-scorer, source-digest, file, and durable
  event verification result for both studies.

The archive has 898 payload files and one `file_manifest.json`. Each payload has
a recorded SHA256 and byte length. Runtime stores include 244 events per study,
including both run completion events. Forecast artifacts are byte-identical
across the two processes. Model weights and the complete upstream CSV are
downloaded from their pinned sources rather than vendored here; every lawful
request and its evaluation target are retained.

Replay without a model download:

```bash
python scripts/verify_chronos2_native_bundle.py \
  evidence/native_chronos2_etth1/audit_bundle.tar.gz --verify-source
```

Add `--official-fev` in the pinned CPU environment to repeat the actual FEV
0.10.0 MAE/RMSE/WQL differential checks. See the
[implementation and negative-results report](../../docs/chronos2_native_closure.md).

The native manifest in `../candidates/` is pending review. These files do not
promote all adapters, close electricity A7, or imply that static features and
joint multi-series requests work.
