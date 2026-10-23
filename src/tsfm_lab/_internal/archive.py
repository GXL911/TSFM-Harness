"""Deterministic archives and safe portable regular-file extraction."""

import gzip
import io
import tarfile
from pathlib import Path, PurePosixPath, PureWindowsPath


def archive_directory(study, destination):
    study, destination = Path(study), Path(destination)
    if destination.resolve().is_relative_to(study.resolve()):
        raise ValueError("archive must be outside the immutable study directory.")
    if destination.exists():
        raise FileExistsError("archive destination already exists.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for path in sorted(study.rglob("*")):
                    if not path.is_file() or path.is_symlink():
                        if path.is_symlink():
                            raise ValueError("study archive cannot contain symbolic links.")
                        continue
                    data = path.read_bytes()
                    entry = tarfile.TarInfo(path.relative_to(study).as_posix())
                    entry.size, entry.mode = len(data), 0o644
                    archive.addfile(entry, io.BytesIO(data))
    return destination


def extract_regular_files(bundle, root, *, require_manifest=True):
    root, names = Path(root), set()
    with tarfile.open(bundle, "r:gz") as archive:
        for entry in archive.getmembers():
            name = PurePosixPath(entry.name)
            if (
                not entry.isfile()
                or name.is_absolute()
                or PureWindowsPath(entry.name).drive
                or "\\" in entry.name
                or ".." in name.parts
                or str(name) != entry.name
                or entry.name in names
            ):
                raise ValueError("study archive requires unique relative regular-file paths.")
            names.add(entry.name)
            destination = root / entry.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(archive.extractfile(entry).read())
    if require_manifest and "manifest.json" not in names:
        raise ValueError("study archive requires its complete file manifest.")
    return names
