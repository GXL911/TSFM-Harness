from tsfm_lab.benchmark.reference import (
    build_backend_mode_rows as legacy_build_backend_mode_rows,
    load_reference_results as legacy_load_reference_results,
    validate_reference_results as legacy_validate_reference_results,
)
from tsfm_lab.diagnostics.fake_holdout import (
    build_backend_mode_rows,
    load_reference_results,
    validate_reference_results,
)
from tsfm_lab.evidence.schema import (
    load_evidence_manifest as legacy_load_evidence_manifest,
    validate_evidence_manifest as legacy_validate_evidence_manifest,
)
from tsfm_lab.verification.backend_smoke import (
    load_evidence_manifest,
    validate_evidence_manifest,
)


def test_legacy_synthetic_reference_imports_are_compatibility_reexports():
    assert legacy_build_backend_mode_rows is build_backend_mode_rows
    assert legacy_load_reference_results is load_reference_results
    assert legacy_validate_reference_results is validate_reference_results


def test_legacy_backend_evidence_imports_are_compatibility_reexports():
    assert legacy_load_evidence_manifest is load_evidence_manifest
    assert legacy_validate_evidence_manifest is validate_evidence_manifest
