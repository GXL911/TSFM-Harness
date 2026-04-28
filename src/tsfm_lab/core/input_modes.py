"""Adapter input mode constants.

Kept as a compatibility import layer. The source of truth lives in
``tsfm_lab.core.contracts`` so validators and metadata share one contract.
"""

from tsfm_lab.core.contracts import (
    API_MULTISERIES,
    FEATURE_AS_ITEM_UNIVARIATE,
    NATIVE_MULTIVARIATE,
    POINT_ONLY_FEATURE_AS_ITEM,
    TARGET_WITH_COVARIATES,
    VALID_ADAPTER_INPUT_MODES,
)

__all__ = [
    "API_MULTISERIES",
    "FEATURE_AS_ITEM_UNIVARIATE",
    "NATIVE_MULTIVARIATE",
    "POINT_ONLY_FEATURE_AS_ITEM",
    "TARGET_WITH_COVARIATES",
    "VALID_ADAPTER_INPUT_MODES",
]
