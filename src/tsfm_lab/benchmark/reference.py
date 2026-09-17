"""Compatibility imports for the legacy synthetic fake-holdout diagnostic.

The canonical owner is :mod:`tsfm_lab.diagnostics.fake_holdout`. This module
remains temporarily so older scripts and imports keep working during the
architecture-compression sprint. It is not benchmark truth.
"""

from tsfm_lab.diagnostics.fake_holdout import (
    build_backend_mode_rows,
    format_float,
    generate_summary,
    load_reference_results,
    make_markdown_table,
    make_semantics_notes,
    validate_reference_payload,
    validate_reference_results,
    validate_summary_is_current,
)

__all__ = [
    "build_backend_mode_rows",
    "format_float",
    "generate_summary",
    "load_reference_results",
    "make_markdown_table",
    "make_semantics_notes",
    "validate_reference_payload",
    "validate_reference_results",
    "validate_summary_is_current",
]
