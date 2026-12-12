"""Tests for dashboard/analysis.py: pure calculations on small, hand-checkable frames."""

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from dashboard import analysis


def history(rows):
    """rows: (site, utc_datetime, temperature, humidity, thi) with THI None for missing values."""
    return pd.DataFrame(
        [{
            "location_key": site.lower(), "location_name": site,
            "timestamp_utc": ts, "temperature_c": t, "relative_humidity_pct": rh,
            "thi_value": thi, "retrieved_at_utc": datetime(2026, 12, 1, tzinfo=timezone.utc),
        } for site, ts, t, rh, thi in rows]
    )


T0 = datetime(2025, 6, 4, 21, tzinfo=timezone.utc)  # 00:00 on 5 June, Saudi time (UTC+3)


def test_prepare_history_converts_utc_to_saudi_time_and_date():
    df = analysis.prepare_history(history([("Mina", T0, 35.0, 40.0, 30.0)]))
    assert df.loc[0, "time"].hour == 0
    assert df.loc[0, "date"] == date(2025, 6, 5)
    assert df.loc[0, "hour"] == 0


def test_prepare_history_does_not_modify_its_input():
    raw = history([("Mina", T0, 35.0, 40.0, 30.0)])
    before = raw.copy()
    analysis.prepare_history(raw)
    pd.testing.assert_frame_equal(raw, before)


def test_site_peaks_reports_each_site_peak_and_orders_by_peak():
    rows = [
        ("Mina", T0, 35, 40, 28.0),
        ("Mina", T0 + timedelta(hours=1), 37, 40, 31.5),
        ("Arafat", T0, 36, 35, 33.2),
        ("Arafat", T0 + timedelta(hours=2), 34, 30, 29.0),
    ]
    peaks = analysis.site_peaks(analysis.prepare_history(history(rows)))
    assert list(peaks["site"]) == ["Arafat", "Mina"]
    assert peaks.iloc[0]["peak_thi"] == pytest.approx(33.2)
    assert peaks.iloc[1]["peak_thi"] == pytest.approx(31.5)
    assert peaks.iloc[1]["peak_time"].hour == 1  # 22:00 UTC on 4 June is 01:00 Saudi time on 5 June
    assert peaks.iloc[0]["hours_with_thi"] == 2


def test_site_peaks_ignores_missing_thi_and_sites_without_thi():
    rows = [
        ("Mina", T0, 35, 40, None),
        ("Mina", T0 + timedelta(hours=1), 35, 40, 29.0),
        ("Arafat", T0, 35, 40, None),
    ]
    peaks = analysis.site_peaks(analysis.prepare_history(history(rows)))
    assert list(peaks["site"]) == ["Mina"]
    assert peaks.iloc[0]["peak_thi"] == pytest.approx(29.0)


def test_site_peaks_empty_when_no_thi_is_stored():
    peaks = analysis.site_peaks(analysis.prepare_history(history([("Mina", T0, 35, 40, None)])))
    assert peaks.empty
    assert list(peaks.columns) == analysis.PEAK_COLUMNS


def test_tied_peaks_are_reported_as_shared_and_first_occurrence_is_kept():
    rows = [
        ("Mina", T0, 35, 40, 31.0),
        ("Mina", T0 + timedelta(hours=5), 35, 40, 31.0),
        ("Arafat", T0 + timedelta(hours=3), 35, 40, 31.0),
    ]
    prepared = analysis.prepare_history(history(rows))
    peaks = analysis.site_peaks(prepared)
    assert analysis.top_sites(peaks) == ["Mina", "Arafat"]
    mina_first = prepared[prepared["site"] == "Mina"]["time"].min()
    assert peaks[peaks["site"] == "Mina"].iloc[0]["peak_time"] == mina_first  # first of the two equal peaks
    lines = analysis.insight_lines(peaks, analysis.hour_profile(prepared))
    assert lines[0].startswith("Mina and Arafat share the highest peak THI of 31.00")


def test_top_sites_is_empty_without_peaks():
    assert analysis.top_sites(pd.DataFrame(columns=analysis.PEAK_COLUMNS)) == []


def test_hour_profile_and_peak_hour_of_day():
    rows = [
        ("Mina", T0, 30, 40, 20.0),                              # 00:00 Saudi
        ("Mina", T0 + timedelta(hours=13), 30, 40, 26.0),        # 13:00 Saudi
        ("Arafat", T0 + timedelta(hours=13), 30, 40, 28.0),      # 13:00 Saudi
        ("Arafat", T0, 30, 40, 22.0),
    ]
    profile = analysis.hour_profile(analysis.prepare_history(history(rows)))
    at_13 = profile[profile["hour"] == 13].sort_values("site")
    assert list(at_13["site"]) == ["Arafat", "Mina"]
    assert list(at_13["mean_thi"]) == pytest.approx([28.0, 26.0])
    hour, value, count = analysis.peak_hour_of_day(profile)
    assert (hour, count) == (13, 2)
    assert value == pytest.approx(27.0)  # mean over sites of the 13:00 means (26 and 28)


def test_peak_hour_of_day_is_none_without_profile():
    assert analysis.peak_hour_of_day(pd.DataFrame(columns=["site", "hour", "mean_thi"])) is None


def test_thi_heatmap_has_one_column_per_hour_and_one_row_per_date():
    rows = [("Mina", T0 + timedelta(hours=h), 30, 40, 20.0 + h) for h in range(0, 48, 6)]
    prepared = analysis.prepare_history(history(rows))
    matrix = analysis.thi_heatmap(prepared)
    assert list(matrix.columns) == list(range(24))
    assert len(matrix.index) == 2
    assert matrix.loc[date(2025, 6, 5), 0] == pytest.approx(20.0)
    assert pd.isna(matrix.loc[date(2025, 6, 5), 1])


def test_temperature_humidity_range_handles_empty_values():
    empty = analysis.temperature_humidity_range(pd.DataFrame({"temperature_c": [], "relative_humidity_pct": []}))
    assert empty["temperature_min"] is None and empty["humidity_max"] is None
    values = analysis.temperature_humidity_range(pd.DataFrame(
        {"temperature_c": [30.0, 35.5, None], "relative_humidity_pct": [40.0, 22.0, 90.0]}))
    assert (values["temperature_min"], values["temperature_max"]) == (30.0, 35.5)
    assert (values["humidity_min"], values["humidity_max"]) == (22.0, 90.0)


def test_identical_series_pairs_detects_shared_grid_cells_only():
    rows = []
    for h in range(3):
        ts = T0 + timedelta(hours=h)
        rows.append(("Mina", ts, 35.0 + h, 40.0, 30.0))
        rows.append(("Muzdalifah", ts, 35.0 + h, 40.0, 30.0))
        rows.append(("Arafat", ts, 36.0, 40.0, 30.0))
    pairs = analysis.identical_series_pairs(analysis.prepare_history(history(rows)))
    assert pairs == [("Mina", "Muzdalifah")]


def test_identical_series_pairs_never_pairs_missing_values():
    rows = [("Mina", T0, None, None, None), ("Arafat", T0, None, None, None)]
    assert analysis.identical_series_pairs(analysis.prepare_history(history(rows))) == []


def test_threshold_hours_counts_hours_at_or_above_the_value():
    rows = [
        ("Mina", T0, 30, 40, 30.0),
        ("Mina", T0 + timedelta(hours=1), 30, 40, 31.0),
        ("Mina", T0 + timedelta(hours=2), 30, 40, 29.9),
        ("Mina", T0 + timedelta(hours=3), 30, 40, None),
    ]
    table = analysis.threshold_hours(analysis.prepare_history(history(rows)), 30.0)
    row = table.iloc[0]
    assert (row["hours_at_or_above"], row["hours_with_thi"]) == (2, 3)
    assert row["share_of_hours"] == pytest.approx(2 / 3)


def test_insight_lines_for_a_single_highest_site_and_spread():
    rows = [("Mina", T0, 30, 40, 30.0), ("Arafat", T0, 30, 40, 33.5)]
    prepared = analysis.prepare_history(history(rows))
    lines = analysis.insight_lines(analysis.site_peaks(prepared), analysis.hour_profile(prepared))
    assert lines[0].startswith("Arafat has the highest peak THI in the period: 33.50 °C at 05 Jun 2025, 00:00")
    assert "gap between the highest and lowest site peak is 3.50 °C" in lines[1]


def test_insight_lines_without_data_say_so():
    assert analysis.insight_lines(pd.DataFrame(columns=analysis.PEAK_COLUMNS), pd.DataFrame()) == [
        "No THI values are stored for the selected period."
    ]


def forecast_summary_row(first, last, valid_hours, name="Mina"):
    return {
        "location_key": name.lower(), "location_name": name, "stored_rows": valid_hours * 2,
        "valid_hours": valid_hours,
        "first_valid_time_utc": first, "last_valid_time_utc": last,
        "highest_revision": 2, "value_changed_rows": 3,
        "last_collected_at_utc": datetime(2026, 12, 5, 12, tzinfo=timezone.utc),
    }


def test_forecast_coverage_reports_span_and_continuity_from_stored_hours():
    contiguous = forecast_summary_row(T0, T0 + timedelta(hours=71), 72, "Mina")
    gapped = forecast_summary_row(T0, T0 + timedelta(hours=71), 70, "Arafat")
    table = analysis.forecast_site_coverage(pd.DataFrame([contiguous, gapped])).set_index("site")
    assert table.loc["Mina", "span_hours"] == 72 and bool(table.loc["Mina", "continuous"])
    assert table.loc["Arafat", "span_hours"] == 72 and not bool(table.loc["Arafat", "continuous"])


def test_forecast_coverage_empty_summary_is_empty():
    assert analysis.forecast_site_coverage(pd.DataFrame()).empty


def test_top_forecast_hours_are_sorted_and_limited():
    frame = pd.DataFrame({
        "site": ["Mina"] * 4, "time": [T0 + timedelta(hours=h) for h in range(4)],
        "thi_value": [20.0, 35.0, None, 31.0], "temperature_c": [30.0] * 4,
        "relative_humidity_pct": [40.0] * 4, "revision": [1] * 4,
    })
    top = analysis.top_forecast_hours(frame, 2)
    assert list(top["thi_value"]) == [35.0, 31.0]


def test_filter_dates_is_inclusive_of_both_ends():
    df = analysis.prepare_history(history([
        ("Mina", datetime(2025, 6, 4, 20, tzinfo=timezone.utc), 30, 40, 20.0),  # 4 June, Saudi 23:00
        ("Mina", datetime(2025, 6, 5, 20, tzinfo=timezone.utc), 30, 40, 21.0),  # 5 June
        ("Mina", datetime(2025, 6, 6, 20, tzinfo=timezone.utc), 30, 40, 22.0),  # 6 June
    ]))
    kept = analysis.filter_dates(df, date(2025, 6, 5), date(2025, 6, 5))
    assert list(kept["thi_value"]) == [21.0]


def test_hours_since_handles_missing_and_timezone_aware_values():
    now = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
    assert analysis.hours_since(None, now) is None
    assert analysis.hours_since(pd.NaT, now) is None
    assert analysis.hours_since(datetime(2026, 12, 12, 9, tzinfo=timezone.utc), now) == pytest.approx(3.0)
