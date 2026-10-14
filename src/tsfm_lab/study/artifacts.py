"""Study file layout and byte IO; semantic identities stay in their owners."""

from __future__ import annotations

import json

from tsfm_lab._internal.canonical import canonical_json, sha256_bytes
from tsfm_lab._internal.durable_io import atomic_write


def write_json(path, raw):
    atomic_write(path, (canonical_json(raw) + "\n").encode("utf-8"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_id_for(plan):
    return "study-" + plan.experiment.suts[0].sut_id


def cell_path(output, cell):
    return output / "cells" / f"{cell.cell_id}.json"


def write_manifest(output):
    manifest = {
        p.relative_to(output).as_posix(): sha256_bytes(p.read_bytes())
        for p in sorted(output.rglob("*"))
        if p.is_file() and p != output / "manifest.json"
    }
    write_json(output / "manifest.json", manifest)


def verify_manifest(output):
    path = output / "manifest.json"
    if not path.exists():
        return
    manifest = read_json(path)
    files = {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} - {
        "manifest.json"
    }
    if files != set(manifest):
        raise ValueError("study manifest file membership mismatch.")
    for name, digest in manifest.items():
        if sha256_bytes((output / name).read_bytes()) != digest:
            raise ValueError(f"study manifest checksum mismatch: {name}.")
