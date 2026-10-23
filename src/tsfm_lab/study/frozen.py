"""Freeze owned inputs and reconstruct their task/request identities."""

from __future__ import annotations

import shutil
from copy import deepcopy
from pathlib import Path

from tsfm_lab._internal.canonical import canonical_json, fingerprint_json
from tsfm_lab.study.artifacts import read_json, write_json
from tsfm_lab.study.config import compile_config


def prepare_study(config, output, *, data_root=None):
    """Retain input CSVs and freeze all requests under a single-writer lock."""
    from tsfm_lab.study.recovery import study_lock

    with study_lock(output):
        return _prepare_study(config, output, data_root=data_root)


def _prepare_study(config, output, *, data_root=None):
    """Retain exact CSVs and freeze all requests/cells without loading a model.

    ``config`` is either a mapping or a JSON path. File paths are resolved under
    ``data_root`` (the configuration's parent by default). Output must be empty.
    """
    config_path = None if isinstance(config, dict) else Path(config)
    raw = deepcopy(config) if config_path is None else read_json(config_path)
    root = (
        Path(data_root)
        if data_root is not None
        else (config_path.parent if config_path else Path.cwd())
    )
    compiled = compile_config(raw, root)
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("study output must be an empty directory.")
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "submitted_config.json", raw)
    frozen_config = deepcopy(raw)
    for source in frozen_config["sources"]:
        destination = f"inputs/{source['source_id']}.csv"
        path = output / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / source["path"], path)
        source["path"] = destination
        source["sha256"] = compiled.sources[source["source_id"]]["sha256"]
    owned = compile_config(frozen_config, output)
    frozen = {"schema_version": 1, "config": frozen_config, "compiled": owned.identity_payload()}
    frozen["fingerprint"] = fingerprint_json(frozen)
    write_json(output / "frozen.json", frozen)
    return frozen


def load_frozen(output):
    frozen = read_json(output / "frozen.json")
    identity = {key: value for key, value in frozen.items() if key != "fingerprint"}
    if fingerprint_json(identity) != frozen["fingerprint"]:
        raise ValueError("frozen study fingerprint mismatch.")
    for source in frozen["config"]["sources"]:
        if source["path"] != f"inputs/{source['source_id']}.csv" or not source.get("sha256"):
            raise ValueError("frozen sources must be checksum-pinned, retained study inputs.")
    # Compilation from the exact retained CSVs checks source hashes, legality,
    # tasks, all request identities and the complete planned denominator.
    compiled = compile_config(frozen["config"], output)
    if canonical_json(compiled.identity_payload()) != canonical_json(frozen["compiled"]):
        raise ValueError("retained data/configuration does not reproduce the frozen study plan.")
    return frozen, compiled
