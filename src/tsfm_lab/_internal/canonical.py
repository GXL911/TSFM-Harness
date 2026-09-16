from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(
    value: Any,
    *,
    error_message: str | None = None,
) -> str:
    """Return the repository-wide canonical JSON encoding.

    Semantic layers remain responsible for deciding *what* belongs in an
    identity payload. This helper owns only the byte-level JSON mechanism.
    """

    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        if error_message is None:
            raise
        raise TypeError(error_message) from exc


def sha256_bytes(data: bytes) -> str:
    """Return a lowercase SHA-256 hex digest for bytes."""

    if not isinstance(data, bytes):
        raise TypeError("data must be bytes.")
    return hashlib.sha256(data).hexdigest()


def sha256_text(value: str) -> str:
    """Return the SHA-256 digest of UTF-8 text."""

    if not isinstance(value, str):
        raise TypeError("value must be a string.")
    return sha256_bytes(value.encode("utf-8"))


def fingerprint_json(
    value: Any,
    *,
    error_message: str | None = None,
) -> str:
    """Fingerprint one semantic payload using canonical JSON plus SHA-256."""

    return sha256_text(canonical_json(value, error_message=error_message))


def validate_sha256_hex(value: str, *, label: str) -> None:
    """Validate one lowercase/uppercase-insensitive SHA-256 hex string."""

    if not isinstance(value, str) or len(value) != 64:
        raise ValueError(f"{label} must be a 64-character SHA-256 hex digest.")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{label} must be hexadecimal.") from exc
