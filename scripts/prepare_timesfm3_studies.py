"""Freeze bounded ETT and unchanged Seoul populations before second-model outcomes."""

import argparse
from copy import deepcopy
from pathlib import Path
import shutil

from tsfm_lab._internal.artifact_io import read_json, write_json
from tsfm_lab.study.frozen import prepare_study
from tsfm_lab.adapters.timesfm3_native import MODEL_ID, REVISION, WEIGHTS_SHA256, UPSTREAM_COMMIT


def study_configs(root):
    seed = read_json(root / "examples/studies/ett_mechanism_probes_v1.json")
    seed.update(
        name="timesfm3-ett-native-v1",
        description="Second native model, predeclared same-history future-calendar comparison",
        max_cells=16,
        metrics=["mae", "rmse"],
        optional_metrics=[],
        max_probe_cells=7,
    )
    seed["sources"][0]["calendar"] = ["hour", "weekday"]
    base = seed["cases"][0]
    base["origins"] = [12000, 12600, 13200, 13800, 14400, 15000, 15600, 16200]
    base["case_id"] = "F"
    history = deepcopy(base)
    history["case_id"] = "H"
    history["past_covariates"] += history.pop("future_covariates")
    seed["cases"] = [history, base]
    route = {
        "model_key": "timesfm3",
        "model_name": "timesfm3_native",
        "model_id": MODEL_ID,
        "adapter_kwargs": {"revision": REVISION, "weights_sha256": WEIGHTS_SHA256, "device": "cpu"},
    }
    seed["models"] = [route]
    seed["comparisons"] = [
        {
            "name": "future-given-same-history",
            "left": {"case_id": "H", "model_key": "timesfm3"},
            "right": {"case_id": "F", "model_key": "timesfm3"},
            "require_same_history": True,
        }
    ]
    seed["probes"][0].update(case_id="F", model_key="timesfm3", check_policy="contract_v2")
    seed["hypotheses"] = [
        "Descriptive H-to-F change; no required improvement and no performance-based gate."
    ]
    seed["limitations"] = [
        "Eight fixed ETT windows, not an official benchmark split or independent population.",
        "ETT outcomes were inspected in past Chronos2 work; second-model outcomes were not used to choose this protocol.",
        "Pretraining overlap unknown; no significance or universal-mechanism claim.",
        "Mask means redaction before official NaN interpolation, not learned missingness treatment.",
        "Static features and joint multi-series requests are unsupported; promoted targets are one joint multivariate group.",
    ]
    seoul = read_json(root / "examples/studies/seoul_bike_formal_v1.json")
    seoul["name"] = "timesfm3-seoul-formal-v1"
    seoul["models"] = [route if m["model_key"] == "chronos2" else m for m in seoul["models"]]
    for comparison in seoul["comparisons"]:
        for side in ("left", "right"):
            comparison[side]["model_key"] = "timesfm3"
    seoul["limitations"] += [
        "Same 28 days and exact T/H/F/O cases as Chronos2 Seoul formal; this second-model plan is fixed before its ETT outcomes.",
        "This is not a new independent dataset population or a duplicate 56-cell pilot.",
    ]
    return {"ett": seed, "seoul": seoul}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ett", type=Path, required=True)
    parser.add_argument("--seoul", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("second-model preparation requires a new directory")
    args.output.mkdir(parents=True)
    shutil.copyfile(args.ett, args.output / "ETTh1.csv")
    (args.output / "data").mkdir()
    shutil.copyfile(args.seoul, args.output / "data/SeoulBikeData.csv")
    records = {}
    for label, config in study_configs(Path(__file__).resolve().parents[1]).items():
        frozen = prepare_study(config, args.output / label, data_root=args.output)
        write_json(args.output / f"{label}.json", config)
        records[label] = {
            "frozen_fingerprint": frozen["fingerprint"],
            "expected_cells": frozen["compiled"]["expected_cells"],
        }
    write_json(
        args.output / "preregistration.json",
        {
            "schema_version": 1,
            "upstream_commit": UPSTREAM_COMMIT,
            "selection": "ETT and Seoul fixed together before second-model outcomes; no accuracy gate",
            "studies": records,
            "expected_probe_jobs": 7,
        },
    )
    print(records)


if __name__ == "__main__":
    main()
