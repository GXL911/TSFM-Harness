from pathlib import Path

from tsfm_lab.benchmark.reference import build_backend_mode_rows, load_reference_results


REFERENCE_PATH = Path("results/fake_holdout_reference.json")


def main() -> None:
    """Print a compact table of registered backend input modes."""

    payload = load_reference_results(REFERENCE_PATH)
    rows = build_backend_mode_rows(payload)

    print("| Backend | Adapter input mode | Family native MV | Environment |")
    print("|---|---|---|---|")
    for row in rows:
        print(
            f"| `{row['model_name']}` | "
            f"`{row['adapter_input_mode']}` | "
            f"`{row['family_native_multivariate']}` | "
            f"`{row['environment']}` |"
        )


if __name__ == "__main__":
    main()
