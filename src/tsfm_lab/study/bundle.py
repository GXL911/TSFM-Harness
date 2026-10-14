"""Portable study archives, verified without inference or network access."""

from __future__ import annotations

import gzip
import io
import tarfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory

from tsfm_lab.study.replay import verify_study


def archive_study(study, destination):
    study, destination = Path(study), Path(destination)
    verify_study(study)
    if destination.resolve().is_relative_to(study.resolve()):
        raise ValueError("archive must be outside the immutable study directory.")
    if destination.exists():
        raise FileExistsError("archive destination already exists.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for path in sorted(study.rglob("*")):
                    if not path.is_file() or path.is_symlink():
                        if path.is_symlink():
                            raise ValueError("study archive cannot contain symbolic links.")
                        continue
                    data = path.read_bytes()
                    entry = tarfile.TarInfo(path.relative_to(study).as_posix())
                    entry.size, entry.mode = len(data), 0o644
                    archive.addfile(entry, io.BytesIO(data))
    return destination


def verify_bundle(bundle, *, verify_source=False, official_fev=False):
    """Use unique relative regular files; never extract links or traversal paths."""
    with TemporaryDirectory(prefix="tsfm-study-replay-") as directory:
        root, names = Path(directory), set()
        with tarfile.open(bundle, "r:gz") as archive:
            for entry in archive.getmembers():
                name = PurePosixPath(entry.name)
                if (
                    not entry.isfile()
                    or name.is_absolute()
                    or PureWindowsPath(entry.name).drive
                    or "\\" in entry.name
                    or ".." in name.parts
                    or str(name) != entry.name
                    or entry.name in names
                ):
                    raise ValueError("study archive requires unique relative regular-file paths.")
                names.add(entry.name)
                destination = root / entry.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.extractfile(entry).read())
        if "manifest.json" not in names:
            raise ValueError("study archive requires its complete file manifest.")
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
