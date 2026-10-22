"""Predeclared populations and fixed visible history for the second native model."""

import importlib.util
import json
from pathlib import Path
import tarfile

from tsfm_lab.study.config import compile_config

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "timesfm3_preparation", ROOT / "scripts/prepare_timesfm3_studies.py"
)
preparation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preparation)


def test_second_model_keeps_seoul_cases_and_bounded_ett_population():
    configs = preparation.study_configs(ROOT)
    original = json.loads(
        (ROOT / "examples/studies/seoul_bike_formal_v1.json").read_text(encoding="utf-8")
    )
    assert configs["seoul"]["cases"] == original["cases"]
    assert configs["seoul"]["sources"] == original["sources"]
    assert configs["seoul"]["max_cells"] == 196
    ett = configs["ett"]
    assert ett["max_cells"] == 16 and ett["max_probe_cells"] == 7
    assert (
        ett["cases"][0]["origins"]
        == ett["cases"][1]["origins"]
        == [12000, 12600, 13200, 13800, 14400, 15000, 15600, 16200]
    )
    assert ett["probes"][0]["check_policy"] == "contract_v2"


def test_ett_H_F_have_identical_visible_history_and_only_F_admits_future(tmp_path):
    with tarfile.open(ROOT / "evidence/research_study_ett/study.tar.gz", "r:gz") as archive:
        member = next(n for n in archive.getnames() if n.endswith("/ETTh1.csv"))
        (tmp_path / "ETTh1.csv").write_bytes(archive.extractfile(member).read())
    compiled = compile_config(preparation.study_configs(ROOT)["ett"], tmp_path)
    assert sum(len(plan.cells) for plan in compiled.plans) == 16
    for left, right in zip(compiled.requests["H"], compiled.requests["F"]):
        assert left.history.equals(right.history)
        assert left.history_available.equals(right.history_available)
        assert not left.future_covariates and len(right.future_covariates) == 4
    assert len(compiled.probe_suites[0].cases) == 7
