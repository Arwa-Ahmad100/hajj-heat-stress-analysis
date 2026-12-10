"""Offline tests for record preparation in src/database/loaders.py. No database is needed.

Inputs are the team's committed samples (data/samples/) and records shaped exactly like the
output of open_meteo_historical.parse_hourly and nasa_power.parse_power.
"""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.database import loaders as db
from src.ingestion import gastat_hajj

ROOT = Path(__file__).resolve().parent.parent
WEATHER_CSV = ROOT / "data" / "samples" / "hajj_1446_era5_land_arafah_day_sample.csv"
HANDOFF_CSV = ROOT / "data" / "samples" / "handoff" / "historical_readings_1446_arafah_day.csv"
GASTAT_CSV = ROOT / "data" / "samples" / "gastat_hajj_statistics.csv"
NASA_ELEVATION_M = 592.96  # grid-cell elevation reported by NASA POWER for all three sites


def historical_record(**overrides):
    """Same keys and types as open_meteo_historical.parse_hourly."""
    record = {
        "location_key": "mina",
        "source": "open-meteo-historical",
        "model": "era5_land",
        "data_type": "historical",
        "timestamp_utc": datetime(2025, 6, 5, 9, tzinfo=timezone.utc),
        "temperature_c": 39.1,
        "relative_humidity_pct": 10,
        "is_valid": True,
        "quality_issues": [],
        "grid_cell_latitude": 21.400002,
        "grid_cell_longitude": 39.90001,
        "elevation_used_for_downscaling_m": 351.0,
        "retrieved_at_utc": datetime(2026, 12, 1, 6, 57, 13, tzinfo=timezone.utc),
    }
    record.update(overrides)
    return record


# ---------------------------------------------------------------- weather


def test_parse_hourly_record_is_prepared_with_season_and_day():
    p = db.prepare_weather_record(historical_record())
    assert p["source_key"] == ("open-meteo-historical", "era5_land", "historical")
    assert p["season_key"] == "1446"
    assert p["dhu_al_hijjah_day"] == 9  # 2025-06-05 12:00 Riyadh = Day of Arafah 1446
    assert p["timestamp_utc"] == datetime(2025, 6, 5, 9, tzinfo=timezone.utc)
    assert p["relative_humidity_pct"] == 10.0
    assert p["elevation_reported_m"] is None


def test_season_boundary_uses_riyadh_local_days():
    # 1446 window starts 2025-06-04 00:00 Riyadh = 2025-06-03 21:00 UTC (hajj_seasons.py).
    assert db.season_for(datetime(2025, 6, 3, 21, tzinfo=timezone.utc)) == ("1446", 8)
    assert db.season_for(datetime(2025, 6, 3, 20, tzinfo=timezone.utc)) == (None, None)
    # Last hour: 13 Dhu al-Hijjah 23:00 Riyadh = 2025-06-09 20:00 UTC; the next hour is outside.
    assert db.season_for(datetime(2025, 6, 9, 20, tzinfo=timezone.utc)) == ("1446", 13)
    assert db.season_for(datetime(2025, 6, 9, 21, tzinfo=timezone.utc)) == (None, None)


def test_hour_outside_any_season_is_kept_without_season():
    p = db.prepare_weather_record(historical_record(timestamp_utc=datetime(2024, 6, 1, 0, tzinfo=timezone.utc)))
    assert p["season_key"] is None and p["dhu_al_hijjah_day"] is None


def test_nasa_power_record_keeps_reported_elevation():
    record = historical_record(source="nasa-power", model="merra2", elevation_used_for_downscaling_m=None)
    record["elevation_reported_m"] = 592.96
    p = db.prepare_weather_record(record)
    assert p["source_key"] == ("nasa-power", "merra2", "historical")
    assert p["elevation_reported_m"] == 592.96


def test_invalid_record_is_kept_with_flags_and_missing_value_not_filled():
    record = historical_record(relative_humidity_pct=None, is_valid=False,
                               quality_issues=["relative_humidity_pct: missing"])
    p = db.prepare_weather_record(record)
    assert p["relative_humidity_pct"] is None
    assert p["is_valid"] is False
    assert p["quality_issues"] == ["relative_humidity_pct: missing"]


def test_season_csv_rows_are_prepared():
    rows = db.read_weather_csv(WEATHER_CSV)
    assert len(rows) == 72
    prepared = [db.prepare_weather_record(r) for r in rows]
    first = prepared[0]
    assert first["location_key"] == "arafat"
    assert first["timestamp_utc"] == datetime(2025, 6, 4, 21, tzinfo=timezone.utc)
    assert first["temperature_c"] == 31.2 and first["relative_humidity_pct"] == 41.0
    assert first["is_valid"] is True and first["quality_issues"] == []
    assert {p["season_key"] for p in prepared} == {"1446"}
    assert {p["dhu_al_hijjah_day"] for p in prepared} == {9}


def test_csv_quality_issues_are_split_on_the_contract_separator():
    record = historical_record(quality_issues="temperature_c: missing; relative_humidity_pct: outside 0-100 (101)",
                               is_valid="False")
    p = db.prepare_weather_record(record)
    assert p["quality_issues"] == ["temperature_c: missing", "relative_humidity_pct: outside 0-100 (101)"]
    assert p["is_valid"] is False


def test_forecast_record_is_rejected():
    with pytest.raises(db.LoadError, match="forecast_revisions"):
        db.prepare_weather_record(historical_record(data_type="forecast", source="open-meteo-forecast"))


def test_timestamp_without_time_zone_is_rejected():
    with pytest.raises(db.LoadError, match="no time zone"):
        db.prepare_weather_record(historical_record(timestamp_utc=datetime(2025, 6, 5, 9)))


def test_non_utc_offset_is_converted_to_utc():
    p = db.prepare_weather_record(historical_record(timestamp_utc="2025-06-05T12:00:00+03:00"))
    assert p["timestamp_utc"] == datetime(2025, 6, 5, 9, tzinfo=timezone.utc)


def test_missing_required_field_is_rejected():
    with pytest.raises(db.LoadError, match="model"):
        db.prepare_weather_record(historical_record(model=None))


def test_season_or_day_that_disagrees_with_hajj_seasons_is_rejected():
    with pytest.raises(db.LoadError, match="hajj_season"):
        db.prepare_weather_record(historical_record(hajj_season="1445"))
    with pytest.raises(db.LoadError, match="dhu_al_hijjah_day"):
        db.prepare_weather_record(historical_record(dhu_al_hijjah_day="10"))


def test_duplicate_hours_in_one_batch_are_rejected_before_any_database_call():
    with pytest.raises(db.LoadError, match="duplicate"):
        db.upsert_weather_readings(None, [historical_record(), historical_record()])


def test_same_hour_from_two_models_is_not_a_duplicate():
    keys = [(p["location_key"], p["source_key"], p["timestamp_utc"]) for p in (
        db.prepare_weather_record(historical_record()),
        db.prepare_weather_record(historical_record(model="ecmwf_ifs")),
    )]
    db._reject_duplicates(keys, "test")  # does not raise


def test_weather_upsert_uses_the_contract_key_and_skips_identical_rows():
    assert "ON CONFLICT (location_id, source_id, timestamp_utc)" in db.UPSERT_WEATHER_SQL
    assert "IS DISTINCT FROM" in db.UPSERT_WEATHER_SQL
    assert "risk" not in db.UPSERT_WEATHER_SQL


def handoff_rows():
    return db.read_weather_csv(HANDOFF_CSV)


def handoff_row(**overrides):
    record = dict(handoff_rows()[0])
    record.update(overrides)
    return record


def test_handoff_sample_has_144_rows_from_two_sources():
    rows = handoff_rows()
    assert len(rows) == 144
    assert {(r["source"], r["model"]) for r in rows} == {("open-meteo-historical", "era5_land"), ("nasa-power", "merra2")}


def test_handoff_era5_rows_keep_their_dem_elevation_and_no_reported_value():
    rows = [r for r in handoff_rows() if r["model"] == "era5_land"]
    assert len(rows) == 72
    for row in rows:
        p = db.prepare_weather_record(row)
        assert p["elevation_used_for_downscaling_m"] == float(row["elevation_m"])
        assert p["elevation_reported_m"] is None
    # One DEM value per site: the three site elevations, not one value for every row.
    per_site = {}
    for row in rows:
        per_site.setdefault(row["location_key"], set()).add(float(row["elevation_m"]))
    assert all(len(values) == 1 for values in per_site.values())
    assert sorted(v for values in per_site.values() for v in values) == [304.0, 313.0, 351.0]


def test_handoff_nasa_rows_keep_the_reported_grid_cell_elevation_only():
    rows = [r for r in handoff_rows() if r["model"] == "merra2"]
    assert len(rows) == 72
    for row in rows:
        p = db.prepare_weather_record(row)
        assert p["elevation_reported_m"] == NASA_ELEVATION_M
        assert p["elevation_used_for_downscaling_m"] is None


def test_handoff_season_key_agrees_with_every_timestamp():
    for row in handoff_rows():
        p = db.prepare_weather_record(row)
        assert p["season_key"] == "1446" == row["season_key"]
        assert p["dhu_al_hijjah_day"] == 9


def test_season_key_that_disagrees_with_the_timestamp_is_rejected_not_ignored():
    with pytest.raises(db.LoadError, match="season_key"):
        db.prepare_weather_record(handoff_row(season_key="1445"))


def test_season_key_outside_any_season_window_is_rejected():
    with pytest.raises(db.LoadError, match="season_key"):
        db.prepare_weather_record(handoff_row(timestamp_utc="2025-01-01T00:00:00+00:00", season_key="1446"))


def test_elevation_kind_that_does_not_match_the_source_is_rejected():
    with pytest.raises(db.LoadError, match="elevation_kind"):
        db.prepare_weather_record(handoff_row(elevation_kind="reported by API (grid cell)"))  # ERA5 row, NASA kind


def test_elevation_without_a_kind_is_rejected():
    with pytest.raises(db.LoadError, match="no elevation_kind"):
        db.prepare_weather_record(handoff_row(elevation_kind=""))


def test_elevation_for_a_source_without_a_documented_meaning_is_rejected():
    with pytest.raises(db.LoadError, match="no documented elevation meaning"):
        db.prepare_weather_record(handoff_row(model="ecmwf_ifs", elevation_kind="90 m DEM at requested point (downscaling)"))


def test_non_numeric_or_non_finite_elevation_is_rejected():
    with pytest.raises(db.LoadError, match="elevation_m"):
        db.prepare_weather_record(handoff_row(elevation_m="high"))
    with pytest.raises(db.LoadError, match="finite"):
        db.prepare_weather_record(handoff_row(elevation_m="nan"))


def test_missing_elevation_stays_null_and_is_not_filled():
    p = db.prepare_weather_record(handoff_row(elevation_m=""))
    assert p["elevation_used_for_downscaling_m"] is None and p["elevation_reported_m"] is None


def test_contract_elevation_columns_still_load_without_handoff_fields():
    record = historical_record(elevation_used_for_downscaling_m=304.0)
    p = db.prepare_weather_record(record)
    assert p["elevation_used_for_downscaling_m"] == 304.0 and p["elevation_reported_m"] is None


def test_handoff_values_reach_prepared_records_for_both_sources():
    prepared = [db.prepare_weather_record(r) for r in handoff_rows()]
    assert sum(p["elevation_used_for_downscaling_m"] is not None for p in prepared) == 72
    assert sum(p["elevation_reported_m"] is not None for p in prepared) == 72
    assert not any(p["elevation_used_for_downscaling_m"] is not None and p["elevation_reported_m"] is not None
                   for p in prepared)


# ---------------------------------------------------------------- GASTAT


def test_gastat_csv_records_are_prepared():
    records = gastat_hajj.read_csv(GASTAT_CSV)
    assert len(records) == 15
    prepared = [db.prepare_statistic_record(r) for r in records]
    first = prepared[0]
    assert first["official_source_id"] == records[0]["source_id"]
    assert first["metric_context_sources"].obj == records[0]["metric_context_sources"]
    assert {p["season_key"] for p in prepared} == {"1444", "1445", "1446"}


def statistic(**overrides):
    record = dict(gastat_hajj.read_csv(GASTAT_CSV)[0])
    record.update(overrides)
    return record


def test_per_site_statistic_is_rejected():
    with pytest.raises(db.LoadError, match="never per-site"):
        db.prepare_statistic_record(statistic(geographic_scope="mina"))


def test_wrong_data_type_negative_value_and_unknown_season_are_rejected():
    with pytest.raises(db.LoadError, match="seasonal_statistic"):
        db.prepare_statistic_record(statistic(data_type="historical"))
    with pytest.raises(db.LoadError, match="non-negative"):
        db.prepare_statistic_record(statistic(metric_value=-1))
    with pytest.raises(db.LoadError, match="not documented"):
        db.prepare_statistic_record(statistic(season_key="1400"))


def test_duplicate_statistics_in_one_batch_are_rejected():
    with pytest.raises(db.LoadError, match="duplicate"):
        db.upsert_hajj_statistics(None, [statistic(), statistic()])


def test_statistic_upsert_uses_the_contract_key():
    assert "ON CONFLICT (season_id, metric_code, geographic_scope)" in db.UPSERT_STAT_SQL
