from pathlib import Path

from tsfm_lab.diagnostics.fake_holdout import (
    build_backend_mode_rows,
    load_reference_results,
)


REFERENCE_PATH = Path("results/fake_holdout_reference.json")


def main() -> None:
    """Print a compact table of synthetic diagnostic backend semantics."""

    payload = load_reference_results(REFERENCE_PATH)
    rows = build_backend_mode_rows(payload)

    print(
        "| Backend | Input layout | Cross-feature semantics | "
        "Uncertainty source | Uses future covariates | Environment |"
    )
    print("|---|---|---|---|---|---|")
    for row in rows:
        print(
            f"| `{row['model_name']}` | "
            f"`{row['input_layout']}` | "
            f"`{row['cross_feature_semantics']}` | "
            f"`{row['uncertainty_source']}` | "
            f"`{row['uses_future_covariates']}` | "
            f"`{row['environment']}` |"
        )


if __name__ == "__main__":
    main()
