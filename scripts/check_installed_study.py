"""Check an installed wheel's console entry and replay outside the checkout.

Pass the isolated environment's Python with --python. No backend or network
is used during this smoke; the test CSV is explicitly synthetic.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    args = parser.parse_args()
    python = args.python.absolute()
    console = python.parent / ("tsfm-study.exe" if os.name == "nt" else "tsfm-study")
    checkout = Path(__file__).resolve().parents[1]
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    environment["PYTHONNOUSERSITE"] = "1"
    with TemporaryDirectory(prefix="tsfm-installed-wheel-") as directory:
        root = Path(directory)
        with (root / "unit.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["date", "target"])
            for i in range(48):
                writer.writerow([(datetime(2020, 1, 1) + timedelta(hours=i)).isoformat(), i])
        config = {
            "schema_version": 1,
            "name": "installed-wheel-smoke",
            "max_cells": 2,
            "sources": [
                {"source_id": "unit", "path": "unit.csv", "time_column": "date", "frequency": "h"}
            ],
            "cases": [
                {
                    "case_id": "target",
                    "source_id": "unit",
                    "target_columns": ["target"],
                    "context_length": 12,
                    "horizon": 4,
                    "origins": [20, 32],
                    "quantiles": [],
                }
            ],
            "models": [{"model_key": "last", "model_name": "last_value"}],
            "metrics": ["mae", "rmse"],
        }
        (root / "config.json").write_text(json.dumps(config))
        for command in (
            [str(console), "--config", "config.json", "--output", "study", "--data-root", ".", "--record-source"],
            [str(console), "--verify", "study", "--verify-source"],
            [str(console), "--resume", "study"],
            [str(console), "--demo", "--output", "demo"],
        ):
            subprocess.run(command, cwd=root, env=environment, check=True)
        for flag, path in (("--explain", "demo/config.json"), ("--inspect", "demo/study")):
            result = subprocess.run(
                [str(console), flag, path, "--format", "json"], cwd=root, env=environment,
                check=True, capture_output=True, text=True,
            )
            view = json.loads(result.stdout)
            assert view["expected_cells"] == 4
            if flag == "--inspect":
                assert view["verified"] and len(view["cells"]) == 4
        code = """
import json, pathlib, sys
import tsfm_lab
from tsfm_lab.study.bundle import archive_study, verify_bundle
from tsfm_lab.study.provenance import repository_provenance
assert not pathlib.Path(tsfm_lab.__file__).resolve().is_relative_to(pathlib.Path(sys.argv[1]))
assert repository_provenance()['source_layout'] == 'installed'
bundle = archive_study('study', 'study.tar.gz')
result = verify_bundle(bundle, verify_source=True)
assert result['expected_cells'] == 2 and result['status_counts'] == {'evaluated': 2}
assert not any(name in sys.modules for name in ('torch', 'chronos', 'transformers', 'fev'))
print(json.dumps({'installed_package': tsfm_lab.__file__, 'replay': result}))
"""
        subprocess.run(
            [str(python), "-c", code, str(checkout)], cwd=root, env=environment, check=True
        )


if __name__ == "__main__":
    main()
