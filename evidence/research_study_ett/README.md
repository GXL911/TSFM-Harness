# Real configurable study: ETTh1 / ETTh2

Executed source: [`8bede71559374676b69d161b72103c689f2d13c0`](https://github.com/GXL911/TSFM-Harness/commit/8bede71559374676b69d161b72103c689f2d13c0).
Frozen plan: `163d741f5ccffbaa13a1ac7c2bbc3feb8733ba7b2783b791c46689fc5127fbdd`.
Configuration: [`examples/studies/ett_information_v1.json`](../../examples/studies/ett_information_v1.json).
User guide and interpretation: [`docs/research_study_entry.md`](../../docs/research_study_entry.md).

| Artifact | Scope |
| --- | --- |
| study.tar.gz | 1,473 files: exact CSV snapshots, frozen plan, all 144 legal requests/predictions, targets, metric/evaluation/experiment evidence, execution events, reports and checksum manifest |
| report.json / report.md | Full automatic report with per-window pairs, micro/macro scores, step/target errors, native semantics, costs and failure denominator |
| summary.json | Concise machine-readable results, fixed checkpoint/weight digest, source pointer, completeness and comparison scope |
| fev_protocol.json | Actual official FEV Task/window/input/truth/evaluation_summary differential on 18 groups and 144 saved forecasts; max difference 4.440892098500626e-16 |
| missing_checkpoint_attempt.tar.gz | First attempt's 1,024 files, retaining 112 failed native jobs and 32 evaluated baselines under the exact same frozen plan |
| missing_checkpoint_attempt.json | Explicit reason and denominator for the earlier failed attempt |
| verification.json | Independent archived replay, including official software source hashes and scope |
| SHA256SUMS | SHA256 of the published companion files |

The first attempt used offline mode after its earlier checkpoint cache had disappeared. No native forecast was produced; those failures are retained. After downloading the exact pinned revision and checking its weight SHA256 and all 67 environment pins, the same plan was run once in a fresh output directory: **144/144 evaluated**. The existing locked CPU environment was reused, not newly created for this run. Run metadata records a clean executing checkout and the local snapshot commit separately from its published source commit.

112 native calls shared one adapter load: 1 cold call, 111 warm calls. Point-only cells retain 32 not-applicable quantile metric records; all 288 required point metrics were computed. 544 of 576 requested metric records were computed overall.

Replay with only core dependencies, without model weights or network access:

```bash
python scripts/verify_forecast_study_bundle.py evidence/research_study_ett/study.tar.gz --verify-source
python scripts/verify_forecast_study_bundle.py evidence/research_study_ett/missing_checkpoint_attempt.tar.gz --verify-source
```

The second command verifies the failed attempt's integrity, not acceptance of its failed jobs. Its native runtime remains `running`, because the existing runtime deliberately cannot emit RunCompleted with failed/uncommitted jobs. The wrapper still finished its one-pass study and retained the failure report.

Using the pinned optional FEV environment:

```bash
python scripts/verify_forecast_study_bundle.py evidence/research_study_ett/study.tar.gz --verify-source --official-fev
```

This compares official window-macro summary with internal macro, on single-target research CSVs. It does not declare multi-target/lag/missing-data equivalence or acceptance of an official benchmark population. Upstream preprocessing callbacks run serially via a scoped execution override; the window and metric implementations are unchanged. ETTh1 outcomes were previously inspected; ETTh2 shares its source/application domain. One-hot changes both representation and covariate count. The saved negative results do not establish a causal mechanism or statistical significance. Candidate evidence does not close A7/G4 or merge the stacked PRs.
