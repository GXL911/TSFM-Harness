"""Replay raw SDAC prices and study evidence without network or model loading."""

from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from tsfm_lab._internal.archive import extract_regular_files
from tsfm_lab._internal.canonical import canonical_json, sha256_bytes
from tsfm_lab.domains.electricity.entsoe import (
    build_study_config,
    materialize_prices,
    parse_price_xml,
)
from tsfm_lab.study.artifacts import read_json
from tsfm_lab.study.frozen import load_frozen
from tsfm_lab.study.replay import verify_study


def verify_entsoe_evidence(evidence):
    """Raw response hashes are recorded once; the study keeps its own manifest.

    Reconstructed prices allow 1e-12 absolute CSV float-decoding roundoff and
    deterministic calendar values 5e-15 math-library roundoff. Original stored
    requests/targets/predictions and scores retain exact study verification.
    """
    evidence = Path(evidence)
    with TemporaryDirectory(prefix="tsfm-entsoe-replay-") as directory:
        root = Path(directory)
        collection, study = root / "collection", root / "study"
        extract_regular_files(evidence / "collection.tar.gz", collection, require_manifest=False)
        saved_quality = read_json(collection / "quality.json")
        materialize_prices(collection)
        quality = read_json(collection / "quality.json")
        for saved, actual in zip(saved_quality["zones"], quality["zones"]):
            if set(saved) != set(actual):
                raise ValueError("saved quality report fields differ from raw reconstruction")
            for key, value in actual.items():
                if isinstance(value, float):
                    equal = math.isclose(saved[key], value, rel_tol=0, abs_tol=1e-12)
                else:
                    equal = saved[key] == value
                if not equal:
                    raise ValueError("saved quality report differs from raw reconstruction: " + key)
        if len(saved_quality["zones"]) != len(quality["zones"]):
            raise ValueError("saved quality report has a different zone denominator")
        extract_regular_files(evidence / "study.tar.gz", study)
        summary = verify_study(study)
        frozen, _ = load_frozen(study)
        expected = build_study_config()
        observed = deepcopy(frozen["config"])
        sources = {s["source_id"]: s for s in expected["sources"]}
        for source in observed["sources"]:
            name = source["source_id"]
            if name not in sources:
                raise ValueError("unplanned source in study")
            retained = pd.read_csv(study / source["path"])
            rebuilt = pd.read_csv(collection / sources[name]["path"])
            if list(retained.columns) != list(rebuilt.columns) or list(
                pd.to_datetime(retained["date"], utc=True)
            ) != list(pd.to_datetime(rebuilt["date"], utc=True)):
                raise ValueError("raw data does not reproduce retained study axes")
            for column in retained.columns:
                if column == "date":
                    continue
                tolerance = 1e-12 if column == "price" else 5e-15
                if not np.allclose(retained[column], rebuilt[column], rtol=0, atol=tolerance):
                    raise ValueError("raw data does not reproduce retained study values: " + column)
            source.pop("sha256")
            source["path"] = sources[name]["path"]
        if canonical_json(observed) != canonical_json(expected):
            raise ValueError("study differs from the predeclared SDAC configuration")
        if read_json(evidence / "report.json") != summary:
            raise ValueError("detached report differs from independent study replay")
        mixed = root / "mixed"
        extract_regular_files(evidence / "mixed_capture.tar.gz", mixed, require_manifest=False)
        rejected_record = read_json(mixed / "receipt.json")
        rejected_data = (mixed / rejected_record["path"]).read_bytes()
        if sha256_bytes(rejected_data) != rejected_record["sha256"]:
            raise ValueError("retained mixed-auction response is corrupted")
        try:
            parse_price_xml(rejected_data, "DE_LU")
        except ValueError as exc:
            if "SDAC sequence 1" not in str(exc):
                raise
        else:
            raise ValueError("mixed-auction capture should be rejected, not deduplicated")
        return {
            "zones": [q["zone"] for q in quality["zones"]],
            "native_intervals_per_zone": [q["intervals"] for q in quality["zones"]],
            "hourly_intervals_per_zone": [q["hourly_intervals"] for q in quality["zones"]],
            "expected_cells": summary["expected_cells"],
            "status_counts": summary["status_counts"],
            "raw_to_inputs_verified": True,
            "scores_independently_replayed": True,
            "mixed_auction_capture_rejected": True,
        }
