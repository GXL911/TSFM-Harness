"""Pack an independently verified study directory into a portable archive."""

import argparse
from pathlib import Path

from tsfm_lab.study.bundle import archive_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(archive_study(args.study, args.output))


if __name__ == "__main__":
    main()
