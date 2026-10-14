"""Golden byte/error contracts across owners of historical JSON identities."""

import importlib

import numpy as np
import pytest

MODULES = (
    "benchmark.control",
    "benchmark.governance",
    "evaluation.records",
    "evaluation.aggregation",
    "evaluation.plan",
    "execution.contracts",
    "execution.worker",
    "execution.persistent",
)


@pytest.mark.parametrize("module", MODULES)
def test_identity_encoding_keeps_unicode_order_and_numeric_bytes(module):
    encode = importlib.import_module("tsfm_lab." + module)._canonical_json
    assert encode({"é": "中", "a": [None, True, -0.0, 1.25, {"z": 1, "a": 2}]}) == (
        '{"a":[null,true,-0.0,1.25,{"a":2,"z":1}],"\\u00e9":"\\u4e2d"}'
    )


@pytest.mark.parametrize("module", MODULES)
def test_nonfinite_identity_preserves_owner_exception_contract(module):
    encode = importlib.import_module("tsfm_lab." + module)._canonical_json
    messages = {
        "benchmark.control": "benchmark identity must contain canonical JSON values.",
        "execution.contracts": "execution metadata must contain canonical JSON values.",
        "evaluation.plan": "metric parameters must contain only finite floats.",
    }
    error = TypeError if module in {"benchmark.control", "execution.contracts"} else ValueError
    with pytest.raises(error) as caught:
        encode({"x": float("nan")})
    if module in messages:
        assert str(caught.value) == messages[module]
    else:
        # CPython versions differ in whether the rejected value is appended.
        assert str(caught.value).startswith("Out of range float values are not JSON compliant")


def test_metric_parameters_keep_normalization_and_string_key_rules():
    from tsfm_lab.evaluation.plan import MetricSpec

    assert MetricSpec.from_dict("mae", params={"x": (np.int64(2), np.float64(0.5))}).params == {
        "x": [2, 0.5]
    }
    with pytest.raises(TypeError, match="metric parameter keys must be strings"):
        MetricSpec.from_dict("mae", params={1: "ambiguous key"})
