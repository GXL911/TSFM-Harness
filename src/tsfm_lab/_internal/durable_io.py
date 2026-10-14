from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from tsfm_lab._internal.canonical import sha256_bytes, validate_sha256_hex

_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9._-]+$")


def safe_component(value: str, *, label: str) -> str:
    """Validate one filesystem path component used by durable stores."""

    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise ValueError(f"{label} must be a non-empty safe path component.")
    if not _SAFE_COMPONENT.fullmatch(value):
        raise ValueError(
            f"{label} must be a safe path component containing only letters, "
            f"digits, '.', '_', and '-': {value!r}."
        )
    return value


def _fsync_directory(path: Path) -> None:
    flags = getattr(os, "O_DIRECTORY", 0) | os.O_RDONLY
    try:
        fd = os.open(path, flags)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write(path: Path, data: bytes) -> None:
    """Atomically replace ``path`` after fsyncing file contents and parent dir."""

    if not isinstance(path, Path):
        path = Path(path)
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes.")

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        _fsync_directory(path.parent)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def persist_immutable(
    path: Path,
    data: bytes,
    *,
    expected_digest: str,
    kind: str,
) -> str:
    """Persist content-addressed bytes idempotently without allowing overwrite."""

    validate_sha256_hex(expected_digest, label="content identity")
    actual_digest = sha256_bytes(data)
    if actual_digest != expected_digest:
        raise RuntimeError(
            f"canonical {kind} bytes digest {actual_digest} does not match "
            f"expected identity {expected_digest}."
        )

    if path.exists():
        existing = path.read_bytes()
        if sha256_bytes(existing) != expected_digest or existing != data:
            raise RuntimeError(
                f"immutable {kind} path {path} contains different or corrupted bytes."
            )
        return expected_digest

    atomic_write(path, data)
    return expected_digest


def read_verified(
    path: Path,
    *,
    expected_digest: str,
    kind: str,
) -> bytes:
    """Read one content-addressed file and verify its declared digest."""

    validate_sha256_hex(expected_digest, label="content identity")
    if not path.exists():
        raise FileNotFoundError(path)
    data = path.read_bytes()
    if sha256_bytes(data) != expected_digest:
        raise RuntimeError(f"{kind} artifact integrity verification failed for {path}.")
    return data
