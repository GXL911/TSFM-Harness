"""Create a clean source release zip.

This script is intentionally independent of git so it can be used on copied
folders or uploaded archives. It excludes local caches, bytecode, temporary
backend outputs, and ad-hoc run artifacts that should not be committed.
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path


EXCLUDED_DIRS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".test_tmp",
    ".tsfm_lab_tmp",
    "__pycache__",
    "build",
    "dist",
    "htmlcov",
}

EXCLUDED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".patch",
}

EXCLUDED_NAMES = {
    ".coverage",
}

EXCLUDED_PATH_PREFIXES = {
    "evidence/runs/",
    "results/runs/",
}


def should_include(path: Path) -> bool:
    """Return whether a repository-relative path belongs in a clean release zip."""

    parts = set(path.parts)
    if parts & EXCLUDED_DIRS:
        return False

    if any(part == "venv" or part.startswith(".venv") for part in path.parts):
        return False

    if path.name in EXCLUDED_NAMES:
        return False

    if path.suffix in EXCLUDED_SUFFIXES:
        return False

    normalized = path.as_posix()
    if any(normalized.startswith(prefix) for prefix in EXCLUDED_PATH_PREFIXES):
        return False

    if path.suffix == ".zip":
        return False

    return True


def make_release_zip(*, repo_root: Path, output_path: Path, archive_root: str) -> int:
    """Write a clean zip archive and return the number of included files."""

    repo_root = repo_root.resolve()
    output_path = output_path.resolve()

    written = 0
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(repo_root.rglob("*")):
            if not path.is_file():
                continue

            rel = path.relative_to(repo_root)
            if not should_include(rel):
                continue

            arcname = Path(archive_root) / rel
            zf.write(path, arcname.as_posix())
            written += 1

    return written


def main() -> None:
    """CLI wrapper for creating a clean source release archive."""

    parser = argparse.ArgumentParser(description="Create a clean TSFM-Harness release zip.")
    parser.add_argument("--repo-root", default=".", help="Repository root to package.")
    parser.add_argument(
        "--output",
        default="../benchmark_clean_release.zip",
        help="Output zip path.",
    )
    parser.add_argument(
        "--archive-root",
        default="benchmark",
        help="Top-level directory name inside the zip.",
    )
    args = parser.parse_args()

    count = make_release_zip(
        repo_root=Path(args.repo_root),
        output_path=Path(args.output),
        archive_root=args.archive_root,
    )
    print(f"Wrote {count} files to {args.output}")


if __name__ == "__main__":
    main()
