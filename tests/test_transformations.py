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


# ================================================================ validation.py

from src.processing.calculate_thi import add_thi_column, calculate_thi  # noqa: E402
from src.processing.validation import (  # noqa: E402
    TEMPERATURE_RANGE_C,
    ValidationError,
    season_for,
    validate_weather_frame,
)


def _validated(*rows):
    cleaned, _ = clean_weather_frame(_frame(*rows))
    return validate_weather_frame(cleaned)


def test_real_sample_passes_validation_unchanged():
    cleaned, _ = clean_weather_frame(read_weather_csvs([SAMPLE_CSV]))
    df, report = validate_weather_frame(cleaned)
    assert report.rows_out == report.rows_in == len(cleaned)
    assert report.rejected == {}
    assert report.rows_valid == len(df)
    assert set(df["hajj_season"]) == {"1446"}
    assert set(df["dhu_al_hijjah_day"]) == {9}


# ---------------------------------------------------------------- value checks (flag, keep)


@pytest.mark.parametrize("rh", ["-1", "100.5", "130"])
def test_humidity_outside_0_100_is_flagged_and_kept(rh):
    df, report = _validated(_row(relative_humidity_pct=rh))
    assert len(df) == 1
    assert not df.loc[0, "is_valid"]
    assert any(i.startswith("relative_humidity_pct: outside 0-100") for i in df.loc[0, "quality_issues"])
    assert df.loc[0, "relative_humidity_pct"] == pytest.approx(float(rh))  # value is not changed
    assert report.flagged_humidity_out_of_range == 1


@pytest.mark.parametrize("rh", ["0", "100"])
def test_humidity_limits_are_valid(rh):
    df, _ = _validated(_row(relative_humidity_pct=rh))
    assert df.loc[0, "is_valid"]


def test_humidity_issue_from_ingestion_is_not_repeated():
    df, _ = _validated(_row(relative_humidity_pct="101", is_valid="False",
                            quality_issues="relative_humidity_pct: outside 0-100 (101)"))
    assert len([i for i in df.loc[0, "quality_issues"] if "outside 0-100" in i]) == 1


@pytest.mark.parametrize("ta", ["56.8", "99", "-90"])
def test_temperature_outside_world_records_is_flagged(ta):
    df, report = _validated(_row(temperature_c=ta))
    assert not df.loc[0, "is_valid"]
    assert any("outside WMO world record range" in i for i in df.loc[0, "quality_issues"])
    assert report.flagged_temperature_out_of_range == 1


@pytest.mark.parametrize("ta", [str(TEMPERATURE_RANGE_C[0]), str(TEMPERATURE_RANGE_C[1]), "49.9"])
def test_temperature_inside_world_records_is_valid(ta):
    df, _ = _validated(_row(temperature_c=ta))
    assert df.loc[0, "is_valid"]


# ---------------------------------------------------------------- structural checks (reject)


def test_forecast_rows_are_rejected():
    df, report = _validated(_row(), _row(data_type="forecast", timestamp_utc="2025-06-05T10:00:00+00:00"))
    assert len(df) == 1
    assert report.rejected == {"data_type is not historical": 1}


def test_unknown_site_is_rejected():
    df, report = _validated(_row(location_key="haram"))
    assert len(df) == 0
    assert report.rejected == {"unknown location_key": 1}


def test_wrong_season_is_rejected():
    df, report = _validated(_row(hajj_season="1445"))
    assert len(df) == 0
    assert report.rejected == {"hajj_season does not match timestamp_utc": 1}


def test_wrong_dhu_al_hijjah_day_is_rejected():
    df, report = _validated(_row(dhu_al_hijjah_day="10"))
    assert report.rejected == {"dhu_al_hijjah_day does not match timestamp_utc": 1}


def test_wrong_riyadh_time_is_rejected():
    df, report = _validated(_row(timestamp_riyadh="2025-06-05T09:00:00+03:00"))
    assert report.rejected == {"timestamp_riyadh is not the same instant as timestamp_utc": 1}


def test_missing_column_raises():
    cleaned, _ = clean_weather_frame(_frame(_row()))
    with pytest.raises(ValidationError):
        validate_weather_frame(cleaned.drop(columns=["is_valid"]))


# ---------------------------------------------------------------- Hijri / Gregorian


@pytest.mark.parametrize(
    "utc, expected",
    [
        # 9 Dhu al-Hijjah 1446 = Day of Arafah, 5 June 2025 (local)
        ("2025-06-05T09:00:00+00:00", ("1446", 9)),
        # 23:00 UTC on 4 June is already 02:00 on 5 June in Riyadh
        ("2025-06-04T23:00:00+00:00", ("1446", 9)),
        # first hour of the season: 00:00 Riyadh on 8 Dhu al-Hijjah (4 June 2025)
        ("2025-06-03T21:00:00+00:00", ("1446", 8)),
        # one hour before the season starts
        ("2025-06-03T20:00:00+00:00", (None, None)),
        # Day of Arafah 1445 = 15 June 2024
        ("2024-06-15T09:00:00+00:00", ("1445", 9)),
    ],
)
def test_season_and_day_follow_the_riyadh_date(utc, expected):
    assert season_for(pd.Timestamp(utc)) == expected


def test_season_columns_are_derived_when_absent():
    df, _ = _validated(_row(hajj_season="", dhu_al_hijjah_day="", timestamp_riyadh=""))
    assert df.loc[0, "hajj_season"] == "1446"
    assert df.loc[0, "dhu_al_hijjah_day"] == 9
    assert df.loc[0, "timestamp_riyadh"].isoformat() == "2025-06-05T12:00:00+03:00"


def test_hour_outside_seasons_gets_no_season():
    df, report = _validated(_row(hajj_season="", dhu_al_hijjah_day="", timestamp_riyadh="",
                                 timestamp_utc="2024-06-01T09:00:00+00:00"))
    assert len(df) == 1 and report.rejected == {}
    assert df.loc[0, "hajj_season"] is None
    assert df.loc[0, "dhu_al_hijjah_day"] is None


# ================================================================ THI on tables


def test_thi_column_uses_the_formula_on_valid_rows():
    df, _ = _validated(_row(temperature_c="40", relative_humidity_pct="50"))
    out = add_thi_column(df)
    # 40 - 0.55 * 0.50 * 25.5 = 32.9875 (hand-calculated, tests/test_thi.py)
    assert out.loc[0, "thi_c"] == pytest.approx(32.9875)


def test_no_thi_for_missing_or_flagged_rows():
    df, _ = _validated(
        _row(),
        _row(timestamp_utc="2025-06-05T10:00:00+00:00", timestamp_riyadh="2025-06-05T13:00:00+03:00",
             temperature_c=""),
        _row(timestamp_utc="2025-06-05T11:00:00+00:00", timestamp_riyadh="2025-06-05T14:00:00+03:00",
             relative_humidity_pct="120"),
    )
    out = add_thi_column(df)
    assert out["thi_c"].notna().tolist() == [True, False, False]


def test_thi_on_real_sample_matches_the_formula_row_by_row():
    cleaned, _ = clean_weather_frame(read_weather_csvs([SAMPLE_CSV]))
    df, _ = validate_weather_frame(cleaned)
    out = add_thi_column(df)
    assert out["thi_c"].notna().all()
    for t, rh, thi in zip(out["temperature_c"], out["relative_humidity_pct"], out["thi_c"]):
        assert thi == pytest.approx(calculate_thi(t, rh))
        # In this dry heat THI is below air temperature (RH < 100 and Ta > 14.5)
        assert thi < t


def test_full_stage_twice_gives_the_same_thi():
    raw = read_weather_csvs([SAMPLE_CSV])
    first = add_thi_column(validate_weather_frame(clean_weather_frame(raw)[0])[0])
    second = add_thi_column(validate_weather_frame(clean_weather_frame(raw)[0])[0])
    pd.testing.assert_series_equal(first["thi_c"], second["thi_c"])
