"""Run reconstruction v2 or independently replay its retained A7 evidence."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tsfm_lab._internal.archive import archive_directory, extract_regular_files
from tsfm_lab.diagnostics.electricity_benchmark import (
    prepare_benchmark,
    run_benchmark,
    verify_benchmark,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--raw-paths", nargs="+", type=Path)
    mode.add_argument("--execute-prepared", type=Path)
    mode.add_argument(
        "--verify", type=Path, help="completed directory or tar.gz; no models or raw files"
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--manifest-root",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data_manifests/electricity/de_lu",
    )
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--verify-source", action="store_true")
    parser.add_argument("--archive", type=Path)
    parser.add_argument(
        "--compare",
        type=Path,
        help="require identical canonical evidence to a previous complete run",
    )
    args = parser.parse_args()
    if args.verify:
        if args.verify.is_dir():
            result = verify_benchmark(args.verify, verify_source=args.verify_source)
        else:
            with TemporaryDirectory(prefix="tsfm-a7-replay-") as directory:
                extract_regular_files(args.verify, directory)
                result = verify_benchmark(directory, verify_source=args.verify_source)
    else:
        if args.raw_paths:
            if args.output is None:
                parser.error("--raw-paths requires --output")
            result = prepare_benchmark(
                args.raw_paths, args.output, manifest_root=args.manifest_root
            )
            if args.prepare_only:
                print(json.dumps(result))
                return
            output = args.output
        else:
            if args.output or args.prepare_only:
                parser.error("--output/--prepare-only belong to --raw-paths")
            output = args.execute_prepared
        result = run_benchmark(output, progress=lambda message: print(message, flush=True))
        if args.compare and result != verify_benchmark(args.compare):
            raise ValueError("A7 complete reproductions differ.")
        if args.archive:
            archive_directory(output, args.archive)
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("expected_cells", "counts", "strict_acceptance", "cell_ledger_sha256")
            }
        )
    )
    if not result["strict_acceptance"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
