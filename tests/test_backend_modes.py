from tsfm_lab.benchmark.reference import build_backend_mode_rows


def test_build_backend_mode_rows():
    payload = {
        "results": [
            {
                "model_name": "toto2",
                "display_name": "Toto2-4m",
                "adapter_input_mode": "native_multivariate",
                "environment": "zero-toto2",
                "model_family_capabilities": {
                    "native_multivariate": "yes",
                },
            }
        ]
    }

    rows = build_backend_mode_rows(payload)

    assert rows == [
        {
            "model_name": "toto2",
            "display_name": "Toto2-4m",
            "adapter_input_mode": "native_multivariate",
            "family_native_multivariate": "yes",
            "environment": "zero-toto2",
        }
    ]
