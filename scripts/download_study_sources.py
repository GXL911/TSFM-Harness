"""Download only checksum-pinned public sources declared in a study config."""

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args()
    for source in json.loads(args.config.read_text())["sources"]:
        relative = Path(source["path"])
        if relative.is_absolute() or ".." in relative.parts:
            parser.error("downloads require relative paths contained in --data-root")
        if not source.get("sha256") or not source.get("url", "").startswith("https://"):
            parser.error("downloads require an HTTPS source URL and a SHA256 pin")
        destination = args.data_root / relative
        if destination.exists():
            if hashlib.sha256(destination.read_bytes()).hexdigest() != source["sha256"]:
                raise ValueError(f"existing source checksum differs: {destination}")
            print(f"verified existing {destination}")
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(dir=destination.parent, delete=False) as target:
                temporary = Path(target.name)
                digest = hashlib.sha256()
                with urllib.request.urlopen(source["url"], timeout=60) as response:
                    for chunk in iter(lambda: response.read(1024 * 1024), b""):
                        digest.update(chunk)
                        target.write(chunk)
            if digest.hexdigest() != source["sha256"]:
                raise ValueError(f"downloaded source checksum differs: {destination}")
            temporary.rename(destination)
            print(f"downloaded and verified {destination}")
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()


if __name__ == "__main__":
    main()
