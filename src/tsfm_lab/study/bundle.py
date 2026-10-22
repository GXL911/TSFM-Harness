"""Portable study archives, verified without inference or network access."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from tsfm_lab.study.replay import verify_study
from tsfm_lab._internal.archive import archive_directory, extract_regular_files


def archive_study(study, destination):
    study, destination = Path(study), Path(destination)
    verify_study(study)
    return archive_directory(study, destination)


def verify_bundle(bundle, *, verify_source=False, official_fev=False):
    """Use unique relative regular files; never extract links or traversal paths."""
    with TemporaryDirectory(prefix="tsfm-study-replay-") as directory:
        root = Path(directory)
        names = extract_regular_files(bundle, root)
        summary = verify_study(root, verify_source=verify_source)
        result = {
            "files_verified": len(names),
            "frozen_fingerprint": summary["frozen_fingerprint"],
            "expected_cells": summary["expected_cells"],
            "status_counts": summary["status_counts"],
            "run_statuses": summary["run_statuses"],
        }
        if "mechanism_probes" in summary:
            result["mechanism_probes"] = summary["mechanism_probes"]
        if official_fev:
            from tsfm_lab.study.fev import compare_fev_study

            differential = compare_fev_study(root)
            result["official_fev"] = {k: v for k, v in differential.items() if k != "comparisons"}
        return result
