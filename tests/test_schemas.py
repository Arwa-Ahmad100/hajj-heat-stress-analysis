"""Tests for the Pandera schemas in src/processing/schemas.py (Member 3). Offline."""

from pathlib import Path

import pandas as pd
import pytest

pandera_errors = pytest.importorskip("pandera.errors")

from src.processing import schemas  # noqa: E402
from src.processing.calculate_thi import add_thi_column  # noqa: E402
from src.processing.cleaning import clean_weather_frame, read_weather_csvs  # noqa: E402
from src.processing.validation import validate_weather_frame  # noqa: E402

SAMPLE_CSV = Path("data/samples/hajj_1446_era5_land_arafah_day_sample.csv")


@pytest.fixture()
def validated():
    cleaned, _ = clean_weather_frame(read_weather_csvs([SAMPLE_CSV]))
    df, _ = validate_weather_frame(cleaned)
    return df


def _fails(check, df, text):
    """The check must fail, and the report must name the broken rule (its error text)."""
    with pytest.raises(pandera_errors.SchemaErrors) as info:
        check(df)
    assert text in str(info.value)


def test_real_sample_meets_both_schemas(validated):
    schemas.check_validated_weather(validated)
    schemas.check_thi(add_thi_column(validated))


def test_valid_row_with_humidity_above_100_is_caught(validated):
    bad = validated.copy()
    bad.loc[0, "relative_humidity_pct"] = 120.0  # is_valid still True
    _fails(schemas.check_validated_weather, bad, "a row marked valid has a missing or implausible")


def test_valid_row_with_missing_temperature_is_caught(validated):
    bad = validated.copy()
    bad.loc[0, "temperature_c"] = float("nan")
    _fails(schemas.check_validated_weather, bad, "a row marked valid has a missing or implausible")


def test_invalid_row_without_a_reason_is_caught(validated):
    bad = validated.copy()
    bad.loc[0, "is_valid"] = False  # no quality issue added
    _fails(schemas.check_validated_weather, bad, "a row marked invalid has no quality issue")


def test_duplicate_natural_key_is_caught(validated):
    bad = pd.concat([validated, validated.iloc[[0]]], ignore_index=True)
    with pytest.raises(pandera_errors.SchemaErrors):
        schemas.check_validated_weather(bad)


def test_unknown_site_is_caught(validated):
    bad = validated.copy()
    bad.loc[0, "location_key"] = "haram"
    with pytest.raises(pandera_errors.SchemaErrors):
        schemas.check_validated_weather(bad)


def test_day_outside_8_to_13_dhu_al_hijjah_is_caught(validated):
    bad = validated.copy()
    bad["dhu_al_hijjah_day"] = bad["dhu_al_hijjah_day"].astype(object)
    bad.loc[0, "dhu_al_hijjah_day"] = 20
    with pytest.raises(pandera_errors.SchemaErrors):
        schemas.check_validated_weather(bad)


def test_riyadh_time_not_matching_utc_is_caught(validated):
    bad = validated.copy()
    bad["timestamp_riyadh"] = bad["timestamp_riyadh"] + pd.Timedelta(hours=1)
    _fails(schemas.check_validated_weather, bad, "timestamp_riyadh is not the same instant")


def test_naive_timestamps_are_caught(validated):
    bad = validated.copy()
    bad["timestamp_utc"] = bad["timestamp_utc"].dt.tz_localize(None)
    with pytest.raises(pandera_errors.SchemaErrors):
        schemas.check_validated_weather(bad)


def test_thi_on_an_invalid_row_is_caught(validated):
    out = add_thi_column(validated)
    bad = out.copy()
    bad.loc[0, "is_valid"] = False
    bad.loc[0, "quality_issues"] = ["temperature_c: missing"]
    _fails(schemas.check_thi, bad, "THI must exist for every valid row")


def test_missing_thi_on_a_valid_row_is_caught(validated):
    bad = add_thi_column(validated)
    bad.loc[0, "thi_c"] = float("nan")
    _fails(schemas.check_thi, bad, "THI must exist for every valid row")


def test_schema_never_changes_the_data(validated):
    before = validated.copy()
    schemas.check_validated_weather(validated)
    pd.testing.assert_frame_equal(validated, before)
