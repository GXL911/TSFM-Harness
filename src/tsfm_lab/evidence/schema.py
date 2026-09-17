"""Compatibility imports for legacy backend smoke evidence paths.

The canonical owner is :mod:`tsfm_lab.verification.backend_smoke`. These
manifests are backend verification diagnostics, not V0.11 EvaluationEvidence
or V0.12 ExperimentEvidence.
"""

from tsfm_lab.verification.backend_smoke import (
    CHECK_STATUSES,
    EVIDENCE_KIND,
    EVIDENCE_SCHEMA_VERSION,
    REQUIRED_CHECKS,
    REQUIRED_TOP_LEVEL_FIELDS,
    load_evidence_manifest,
    validate_evidence_manifest,
)

__all__ = [
    "CHECK_STATUSES",
    "EVIDENCE_KIND",
    "EVIDENCE_SCHEMA_VERSION",
    "REQUIRED_CHECKS",
    "REQUIRED_TOP_LEVEL_FIELDS",
    "load_evidence_manifest",
    "validate_evidence_manifest",
]
