"""Backend verification utilities that are not evaluation or benchmark truth."""

from tsfm_lab.verification.backend_smoke import (
    EVIDENCE_KIND,
    EVIDENCE_SCHEMA_VERSION,
    load_evidence_manifest,
    validate_evidence_manifest,
)

load_backend_smoke_manifest = load_evidence_manifest
validate_backend_smoke_manifest = validate_evidence_manifest

__all__ = [
    "EVIDENCE_KIND",
    "EVIDENCE_SCHEMA_VERSION",
    "load_backend_smoke_manifest",
    "load_evidence_manifest",
    "validate_backend_smoke_manifest",
    "validate_evidence_manifest",
]
