import pytest

from tsfm_lab.tasks import (
    DatasetSpec,
    FeatureAvailabilityKind,
    FeatureAvailabilityRule,
    ForecastOrigin,
    ForecastTaskSpec,
    InformationAvailabilityContract,
)


def make_dataset() -> DatasetSpec:
    return DatasetSpec(
        dataset_id="demo-hourly",
        target_columns=("target",),
        past_covariates=("observed_load",),
        future_covariates=("calendar",),
        static_features=("zone",),
        frequency="h",
        timezone="Europe/Berlin",
        time_column="timestamp",
    )


def test_default_availability_contract_matches_dataset_roles() -> None:
    task = ForecastTaskSpec(
        task_id="demo",
        dataset=make_dataset(),
        horizon=24,
        context_length=168,
    )

    assert task.availability is not None
    assert task.availability.rule_for("target").kind is FeatureAvailabilityKind.TARGET
    assert task.availability.rule_for("observed_load").kind is FeatureAvailabilityKind.OBSERVED
    assert task.availability.rule_for("calendar").kind is FeatureAvailabilityKind.KNOWN_FUTURE
    assert task.availability.rule_for("zone").kind is FeatureAvailabilityKind.STATIC


def test_dataset_roles_must_not_overlap() -> None:
    with pytest.raises(ValueError, match="appears in both"):
        DatasetSpec(
            dataset_id="bad",
            target_columns=("y",),
            future_covariates=("y",),
        )


def test_known_future_lookahead_must_cover_horizon() -> None:
    dataset = DatasetSpec(
        dataset_id="limited-calendar",
        target_columns=("target",),
        future_covariates=("weather_forecast",),
    )
    availability = InformationAvailabilityContract(
        (
            FeatureAvailabilityRule(
                "target",
                FeatureAvailabilityKind.TARGET,
                max_future_steps=0,
            ),
            FeatureAvailabilityRule(
                "weather_forecast",
                FeatureAvailabilityKind.KNOWN_FUTURE,
                max_future_steps=12,
            ),
        )
    )

    with pytest.raises(ValueError, match="shorter than horizon=24"):
        ForecastTaskSpec(
            task_id="insufficient-lookahead",
            dataset=dataset,
            horizon=24,
            availability=availability,
        )


def test_custom_publication_lag_is_part_of_task_contract() -> None:
    dataset = DatasetSpec(
        dataset_id="lagged",
        target_columns=("target",),
        past_covariates=("reported_load",),
    )
    availability = InformationAvailabilityContract(
        (
            FeatureAvailabilityRule(
                "target",
                FeatureAvailabilityKind.TARGET,
                max_future_steps=0,
            ),
            FeatureAvailabilityRule(
                "reported_load",
                FeatureAvailabilityKind.OBSERVED,
                publication_lag_steps=2,
                max_future_steps=0,
            ),
        )
    )
    task = ForecastTaskSpec(
        task_id="lagged-task",
        dataset=dataset,
        horizon=6,
        availability=availability,
    )

    assert task.availability is not None
    assert task.availability.rule_for("reported_load").publication_lag_steps == 2


def test_origin_uses_target_start_half_open_intervals() -> None:
    origin = ForecastOrigin(target_start_index=100, origin_id="o100")

    assert origin.context_bounds(context_length=24) == (76, 100)
    assert origin.target_bounds(horizon=12) == (100, 112)


def test_task_validates_origin_context_and_target_bounds() -> None:
    task = ForecastTaskSpec(
        task_id="windowed",
        dataset=DatasetSpec(dataset_id="d", target_columns=("y",)),
        horizon=12,
        context_length=48,
    )

    task.validate_origin(ForecastOrigin(target_start_index=100), total_length=112)

    with pytest.raises(ValueError, match="not enough history"):
        task.validate_origin(ForecastOrigin(target_start_index=32), total_length=100)

    with pytest.raises(ValueError, match="exceeds available data"):
        task.validate_origin(ForecastOrigin(target_start_index=101), total_length=112)


def test_task_fingerprint_is_stable_and_semantic() -> None:
    dataset = make_dataset()
    left = ForecastTaskSpec(
        task_id="demo",
        dataset=dataset,
        horizon=24,
        context_length=168,
    )
    same = ForecastTaskSpec(
        task_id="demo",
        dataset=dataset,
        horizon=24,
        context_length=168,
    )
    changed = ForecastTaskSpec(
        task_id="demo",
        dataset=dataset,
        horizon=48,
        context_length=168,
    )

    assert left.fingerprint() == same.fingerprint()
    assert left.fingerprint() != changed.fingerprint()
    assert len(left.fingerprint()) == 64
