from tsfm_lab.benchmark.reference import build_backend_mode_rows


def test_build_backend_mode_rows():
    payload = {
        "results": [
            {
                "model_name": "toto2",
                "display_name": "Toto2-4m",
                "environment": "zero-toto2",
                "forecast_semantics": {
                    "input_layout": "joint_matrix",
                    "cross_feature_semantics": "learned_joint",
                    "uncertainty_source": "native_quantiles",
                    "uses_future_covariates": False,
                },
            }
        ]
    }

    rows = build_backend_mode_rows(payload)

    assert rows == [
            {
                "model_name": "toto2",
                "display_name": "Toto2-4m",
                "input_layout": "joint_matrix",
                "cross_feature_semantics": "learned_joint",
                "uncertainty_source": "native_quantiles",
                "uses_future_covariates": "False",
                "environment": "zero-toto2",
            }
    ]
