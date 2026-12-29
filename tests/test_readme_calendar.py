"""Match the H/F table to the archived score reports without loading models."""

import json
from pathlib import Path


def test_calendar_table():
    root = Path(__file__).resolve().parents[1]
    page = (root / "README.md").read_text(encoding="utf-8")
    assert "H = target history + historical calendar" in page
    assert "F = H + known future calendar" in page
    config = root / "examples/studies/seoul_bike_formal_v1.json"
    cases = {
        r["case_id"]: r for r in json.loads(config.read_text(encoding="utf-8"))["cases"]
    }
    assert cases["T"]["origins"] == cases["H"]["origins"] == cases["F"]["origins"]
    assert not cases["H"].get("future_covariates")
    assert not cases["T"].get("future_covariates")
    assert cases["H"]["past_covariates"] == cases["F"]["future_covariates"]
    assert not cases["T"].get("past_covariates")
    for path, model, source, label in (
        (
            "research_study_seoul/report.md",
            "chronos2",
            "uci-seoul-bike",
            "Seoul · Chronos-2",
        ),
        (
            "timesfm3_native_v1/seoul_report.md",
            "timesfm3",
            "uci-seoul-bike",
            "Seoul · TimesFM-3",
        ),
        (
            "research_study_entsoe/report.md",
            "chronos2",
            "DE_LU-native",
            "DE-LU · Chronos-2 · 15 min",
        ),
        (
            "research_study_entsoe/report.md",
            "chronos2",
            "DE_LU-hourly",
            "DE-LU · Chronos-2 · hourly",
        ),
        (
            "research_study_entsoe/report.md",
            "chronos2",
            "FR-native",
            "FR · Chronos-2 · 15 min",
        ),
        (
            "research_study_entsoe/report.md",
            "chronos2",
            "FR-hourly",
            "FR · Chronos-2 · hourly",
        ),
    ):
        scores = {}
        n = 28 if label.startswith("Seoul") else 7
        for line in (root / "evidence" / path).read_text(encoding="utf-8").splitlines():
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) != 7 or cells[1] != model or cells[4] != "mae":
                continue
            if cells[0].startswith(source + " / "):
                assert cells[2] == f"{n}/{n}"
                scores[cells[0][-1]] = float(cells[5])
        h, f = scores["H"], scores["F"]
        assert (
            f"| {label} | {n} | {h:.2f} | {f:.2f} | {100 * (f / h - 1):+.2f}% |" in page
        )
        if n == 28:
            assert f"{scores['T']:.2f} for {label.split()[-1]}" in page
