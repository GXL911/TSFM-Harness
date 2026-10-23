"""Record executing source/environment in checkouts and installed packages."""

from __future__ import annotations

import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab.adapters.routes import ROUTE_DEFINITIONS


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
            *(root / "constraints").glob("*.txt"),
        ]
        hashes.update(
            (p.relative_to(root).as_posix(), sha256_bytes(p.read_bytes()))
            for p in sorted(paths)
            if p.is_file()
        )
    return hashes


def _version(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def route_environment(route, root):
    """Record observed distributions and available reference profiles per route.

    A profile being present does not establish it was used to install packages.
    Missing distributions/profiles are explicit, including installed-wheel layout.
    """
    definition = ROUTE_DEFINITIONS.get(route.model_name)
    if definition is None:
        return {"route": route.to_dict(), "registered": False}
    profiles = {}
    for name in definition.constraint_profiles:
        path = root / name if root is not None else None
        profiles[name] = sha256_bytes(path.read_bytes()) if path and path.is_file() else None
    return {
        "route": route.to_dict(),
        "registered": True,
        "adapter": definition.module + "." + definition.class_name,
        "capability_profile": definition.capability_profile,
        "packages": {name: _version(name) for name in definition.packages},
        "reference_profiles": profiles,
        "scope": "observed package versions and reference file hashes; installation profile and checkpoint execution not verified",
    }


def repository_provenance(source_commit=None, *, model_routes=(), record_source=True):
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
    names = {
        "tsfm-harness",
        "numpy",
        "pandas",
        "torch",
        "chronos-forecasting",
        "transformers",
        "huggingface-hub",
        "fev",
    }
    model_routes = tuple(model_routes)
    for route in model_routes:
        definition = ROUTE_DEFINITIONS.get(route.model_name)
        if definition is not None:
            names.update(definition.packages)
    for name in sorted(names):
        version = _version(name)
        if version is not None:
            packages[name] = version
    return {
        "published_source_commit": source_commit,
        "local_commit": commit,
        "dirty": dirty,
        "source_layout": "checkout" if root is not None else "installed",
        "source_hashes": source_hashes() if record_source else None,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": packages,
        "model_routes": [route_environment(route, root) for route in model_routes],
    }
