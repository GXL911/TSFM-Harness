"""Non-canonical diagnostics for adapter and synthetic smoke workflows.

Diagnostics may validate or summarize artifacts, but they do not own task,
execution, evaluation, or benchmark truth.
"""

from tsfm_lab.diagnostics.fake_holdout import (
    build_backend_mode_rows,
    generate_summary,
    load_reference_results,
    validate_reference_payload,
    validate_reference_results,
    validate_summary_is_current,
)

__all__ = [
    "build_backend_mode_rows",
    "generate_summary",
    "load_reference_results",
    "validate_reference_payload",
    "validate_reference_results",
    "validate_summary_is_current",
]
