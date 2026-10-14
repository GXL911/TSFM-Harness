"""Record executing source/environment in checkouts and installed packages."""

from __future__ import annotations

import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path

from tsfm_lab._internal.canonical import sha256_bytes


def _source_layout():
    package = Path(__file__).resolve().parents[1]
    root = package.parent.parent
    checkout = package == root / "src/tsfm_lab" and (root / "pyproject.toml").is_file()
    return package, root if checkout else None


def source_hashes():
    """Hash package bytes, plus available checkout scripts/configuration.

    Package keys use the same logical paths in both layouts. An installed
    package does not claim to contain the checkout's scripts or backend lock.
    """
    package, root = _source_layout()
    hashes = {
        "src/tsfm_lab/" + p.relative_to(package).as_posix(): sha256_bytes(p.read_bytes())
        for p in sorted(package.rglob("*.py"))
    }
    if root is not None:
        paths = [
            *(root / "scripts").glob("*.py"),
            root / "pyproject.toml",
            root / "constraints/chronos2_native_cpu.txt",
        ]
        hashes.update(
            (p.relative_to(root).as_posix(), sha256_bytes(p.read_bytes()))
            for p in sorted(paths)
            if p.is_file()
        )
    return hashes


def repository_provenance(source_commit=None):
    _, root = _source_layout()
    commit, dirty = None, None
    if root is not None:
        try:
            commit = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL
            ).strip()
            dirty = bool(
                subprocess.check_output(
                    ["git", "status", "--porcelain"], cwd=root, text=True, stderr=subprocess.DEVNULL
                ).strip()
            )
        except (OSError, subprocess.CalledProcessError):
            commit, dirty = None, None
    packages = {}
    for name in (
        "tsfm-harness",
        "numpy",
        "pandas",
        "torch",
        "chronos-forecasting",
        "transformers",
        "huggingface-hub",
        "fev",
    ):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    return {
        "published_source_commit": source_commit,
        "local_commit": commit,
        "dirty": dirty,
        "source_layout": "checkout" if root is not None else "installed",
        "source_hashes": source_hashes(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": packages,
    }
