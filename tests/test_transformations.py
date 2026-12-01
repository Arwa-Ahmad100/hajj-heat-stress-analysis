"""Tests for src/processing/cleaning.py (Member 3). Offline: no internet, no database."""

import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from src.processing.cleaning import (
    CleaningError,
    clean_weather_frame,
    read_weather_csvs,
    to_records,
)

SAMPLE_CSV = Path("data/samples/hajj_1446_era5_land_arafah_day_sample.csv")


def _row(**overrides):
    """One season-CSV row as text, like the collectors write it."""
    row = {
        "hajj_season": "1446",
        "dhu_al_hijjah_day": "9",
        "location_key": "arafat",
        "source": "open-meteo-historical",
        "model": "era5_land",
        "data_type": "historical",
        "timestamp_utc": "2025-06-05T09:00:00+00:00",
        "timestamp_riyadh": "2025-06-05T12:00:00+03:00",
        "temperature_c": "44.1",
        "relative_humidity_pct": "12",
        "is_valid": "True",
        "quality_issues": "",
        "grid_cell_latitude": "21.400002",
        "grid_cell_longitude": "40.0",
        "elevation_used_for_downscaling_m": "304.0",
        "retrieved_at_utc": "2026-12-01T06:57:12+00:00",
    }
    row.update(overrides)
    return row


def _frame(*rows):
    return pd.DataFrame(list(rows))


# ---------------------------------------------------------------- real sample file


def test_real_sample_cleans_without_losing_rows():
    raw = read_weather_csvs([SAMPLE_CSV])
    df, report = clean_weather_frame(raw)
    assert report.rows_in == len(raw) > 0
    assert report.rows_out == len(raw)
    assert report.rejected_bad_timestamp == 0
    assert report.exact_duplicates_removed == 0
    assert str(df["timestamp_utc"].dt.tz) == "UTC"
    assert df["temperature_c"].dtype == "float64"


def test_reading_the_same_file_twice_removes_the_copies():
    raw = read_weather_csvs([SAMPLE_CSV, SAMPLE_CSV])
    df, report = clean_weather_frame(raw)
    assert report.exact_duplicates_removed == len(raw) // 2
    assert len(df) == len(raw) // 2


# ---------------------------------------------------------------- types and text


def test_types_are_converted_and_keys_normalised():
    df, _ = clean_weather_frame(_frame(_row(location_key="  Arafat ", model="ERA5_LAND")))
    assert df.loc[0, "location_key"] == "arafat"
    assert df.loc[0, "model"] == "era5_land"
    assert df.loc[0, "temperature_c"] == pytest.approx(44.1)
    assert df.loc[0, "relative_humidity_pct"] == pytest.approx(12.0)
    assert df.loc[0, "is_valid"] is True or df.loc[0, "is_valid"] == True  # noqa: E712
    assert df.loc[0, "timestamp_utc"] == pd.Timestamp("2025-06-05T09:00:00Z")


def test_riyadh_offset_is_converted_to_utc():
    df, _ = clean_weather_frame(_frame(_row(timestamp_utc="2025-06-05T12:00:00+03:00")))
    assert df.loc[0, "timestamp_utc"] == pd.Timestamp("2025-06-05T09:00:00Z")


def test_quality_issues_become_a_list():
    df, _ = clean_weather_frame(_frame(_row(quality_issues="a: x; b: y", is_valid="False")))
    assert df.loc[0, "quality_issues"] == ["a: x", "b: y"]


# ---------------------------------------------------------------- timestamps


@pytest.mark.parametrize("bad", ["2025-06-05T09:00:00", "not a date", ""])
def test_timestamp_without_offset_or_unparseable_is_rejected(bad):
    df, report = clean_weather_frame(_frame(_row(), _row(timestamp_utc=bad)))
    assert len(df) == 1
    assert report.rejected_bad_timestamp == 1
    assert report.rejected_examples


# ---------------------------------------------------------------- missing values


def test_missing_value_is_kept_flagged_and_not_filled():
    df, report = clean_weather_frame(_frame(_row(temperature_c="")))
    assert len(df) == 1
    assert math.isnan(df.loc[0, "temperature_c"])
    assert not df.loc[0, "is_valid"]
    assert "temperature_c: missing" in df.loc[0, "quality_issues"]
    assert report.missing_values["temperature_c"] == 1


def test_missing_issue_from_ingestion_is_not_repeated():
    df, _ = clean_weather_frame(
        _frame(_row(relative_humidity_pct="", is_valid="False", quality_issues="relative_humidity_pct: missing"))
    )
    assert df.loc[0, "quality_issues"].count("relative_humidity_pct: missing") == 1


def test_non_numeric_value_is_flagged_as_wrong_type():
    df, report = clean_weather_frame(_frame(_row(relative_humidity_pct="abc")))
    assert not df.loc[0, "is_valid"]
    assert "relative_humidity_pct: wrong type" in df.loc[0, "quality_issues"]
    assert report.wrong_type_values["relative_humidity_pct"] == 1


# ---------------------------------------------------------------- duplicates


def test_identical_rows_collected_twice_keep_one_copy():
    first = _row(retrieved_at_utc="2026-12-01T06:00:00+00:00")
    again = _row(retrieved_at_utc="2026-12-01T07:00:00+00:00")
    df, report = clean_weather_frame(_frame(first, again))
    assert len(df) == 1
    assert report.exact_duplicates_removed == 1
    assert report.conflicting_duplicates_removed == 0


def test_conflicting_rows_keep_the_latest_collection():
    old = _row(temperature_c="40.0", retrieved_at_utc="2026-12-01T06:00:00+00:00")
    new = _row(temperature_c="41.5", retrieved_at_utc="2026-12-01T07:00:00+00:00")
    df, report = clean_weather_frame(_frame(new, old))  # order in the file does not matter
    assert len(df) == 1
    assert df.loc[0, "temperature_c"] == pytest.approx(41.5)
    assert report.conflicting_duplicates_removed == 1


def test_different_models_for_the_same_hour_are_not_duplicates():
    df, report = clean_weather_frame(_frame(_row(), _row(model="ecmwf_ifs", temperature_c="43.0")))
    assert len(df) == 2
    assert report.exact_duplicates_removed == report.conflicting_duplicates_removed == 0


def test_cleaning_twice_gives_the_same_result():
    raw = _frame(_row(), _row(temperature_c=""), _row(timestamp_utc="2025-06-05T10:00:00+00:00"))
    once, _ = clean_weather_frame(raw)
    text_again = once.astype(object).assign(
        timestamp_utc=once["timestamp_utc"].map(lambda t: t.isoformat()),
        retrieved_at_utc=once["retrieved_at_utc"].map(lambda t: t.isoformat()),
        temperature_c=once["temperature_c"].map(lambda v: "" if pd.isna(v) else str(v)),
        relative_humidity_pct=once["relative_humidity_pct"].map(str),
        is_valid=once["is_valid"].map(str),
        quality_issues=once["quality_issues"].map("; ".join),
    )
    twice, report = clean_weather_frame(text_again)
    assert report.rows_out == len(once)
    assert twice["quality_issues"].tolist() == once["quality_issues"].tolist()
    assert twice["is_valid"].tolist() == once["is_valid"].tolist()


# ---------------------------------------------------------------- errors and hand-over


def test_missing_required_column_raises():
    with pytest.raises(CleaningError):
        clean_weather_frame(_frame(_row()).drop(columns=["timestamp_utc"]))


def test_to_records_turns_nan_into_none_and_keeps_utc():
    df, _ = clean_weather_frame(_frame(_row(temperature_c="")))
    record = to_records(df)[0]
    assert record["temperature_c"] is None
    assert isinstance(record["timestamp_utc"], datetime)
    assert record["timestamp_utc"].tzinfo is not None
    assert record["timestamp_utc"] == datetime(2025, 6, 5, 9, tzinfo=timezone.utc)


def test_input_frame_is_not_modified():
    raw = _frame(_row())
    copy = raw.copy()
    clean_weather_frame(raw)
    pd.testing.assert_frame_equal(raw, copy)
