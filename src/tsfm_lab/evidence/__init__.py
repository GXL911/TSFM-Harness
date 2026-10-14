"""Compatibility package for legacy backend verification imports.

Canonical backend smoke verification lives in :mod:`tsfm_lab.verification`.
This package is retained temporarily for compatibility only.
"""

from tsfm_lab.verification.backend_smoke import (
    EVIDENCE_SCHEMA_VERSION,
    load_evidence_manifest,
    validate_evidence_manifest,
)

__all__ = [
    "EVIDENCE_SCHEMA_VERSION",
    "load_evidence_manifest",
    "validate_evidence_manifest",
]
