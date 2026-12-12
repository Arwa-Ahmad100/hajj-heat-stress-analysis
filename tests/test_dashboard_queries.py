"""Tests for the redesign queries in dashboard/queries.py: read-only SQL and the frames they return."""

import re
from types import SimpleNamespace
from unittest.mock import MagicMock

import pandas as pd

from dashboard import queries

WRITE_WORDS = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|COPY)\b", re.I)

ALL_SQL = [
    queries.SITES_SQL,
    queries.HISTORICAL_ALL_SQL,
    queries.FORECAST_LATEST_ALL_SQL,
    queries.SOURCE_SUMMARY_SQL,
    queries.DUPLICATE_ROWS_SQL,
    queries.THI_COVERAGE_SQL,
    queries.TABLE_COUNTS_SQL,
    queries.FORECAST_REVISIONS_SUMMARY_SQL,
]


def fake_conn(columns, rows):
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.description = [SimpleNamespace(name=column) for column in columns]
    cursor.fetchall.return_value = rows
    return conn, cursor


def test_every_redesign_statement_is_a_read_only_select():
    for sql in ALL_SQL:
        stripped = sql.strip()
        assert stripped.upper().startswith("SELECT"), stripped[:40]
        assert not WRITE_WORDS.search(sql), "a write keyword appears in a dashboard query"


def test_queries_that_vary_use_bound_parameters_and_no_string_formatting():
    conn, cursor = fake_conn(["location_key"], [])
    queries.get_sites(conn)
    assert cursor.execute.call_args.args[1] is None  # no parameters needed
    for sql in ALL_SQL:
        assert "{" not in sql and "%(" not in sql  # no f-string or named-format leftovers


def test_all_historical_query_keeps_only_valid_era5_readings_and_orders_by_site_and_time():
    columns = ["location_key", "location_name", "timestamp_utc", "temperature_c",
               "relative_humidity_pct", "thi_value", "retrieved_at_utc"]
    conn, cursor = fake_conn(columns, [("mina", "Mina", "2025-06-04T21:00:00+00:00", 30.0, 40.0, 28.0, None)])
    df = queries.get_all_historical_weather(conn)
    assert list(df.columns) == columns
    assert len(df) == 1
    sql = cursor.execute.call_args.args[0]
    assert "w.is_valid = TRUE" in sql
    assert "s.model = 'era5_land'" in sql
    assert "ORDER BY l.location_key, w.timestamp_utc" in sql


def test_all_forecast_query_reads_the_latest_revision_view():
    columns = ["location_key", "location_name", "valid_time_utc", "revision",
               "temperature_c", "relative_humidity_pct", "thi_value", "forecast_retrieved_at_utc"]
    conn, cursor = fake_conn(columns, [])
    df = queries.get_all_latest_forecast(conn)
    assert df.empty and list(df.columns) == columns
    assert "FROM latest_forecast_thi" in cursor.execute.call_args.args[0]


def test_duplicate_rows_returns_an_integer():
    conn, _ = fake_conn(["duplicate_rows"], [(0,)])
    assert queries.get_duplicate_rows(conn) == 0
    conn, _ = fake_conn(["duplicate_rows"], [(2,)])
    assert queries.get_duplicate_rows(conn) == 2


def test_source_summary_counts_invalid_and_missing_measurements_separately():
    sql = queries.SOURCE_SUMMARY_SQL
    assert "FILTER (WHERE NOT w.is_valid)" in sql
    assert "w.temperature_c IS NULL OR w.relative_humidity_pct IS NULL" in sql


def test_thi_coverage_counts_valid_readings_and_those_with_thi():
    conn, cursor = fake_conn(["valid_readings", "readings_with_thi"], [(144, 144)])
    df = queries.get_thi_coverage(conn)
    assert int(df.iloc[0]["readings_with_thi"]) == 144
    assert "WHERE w.is_valid = TRUE" in cursor.execute.call_args.args[0]


def test_forecast_revisions_summary_is_grouped_per_site_and_only_counts_forecast_sources():
    columns = ["location_key", "location_name", "stored_rows", "valid_hours", "first_valid_time_utc",
               "last_valid_time_utc", "highest_revision", "value_changed_rows", "last_collected_at_utc"]
    conn, cursor = fake_conn(columns, [])
    frame = queries.get_forecast_revisions_summary(conn)
    assert isinstance(frame, pd.DataFrame) and list(frame.columns) == columns
    sql = cursor.execute.call_args.args[0]
    assert "GROUP BY l.location_key, l.location_name" in sql
    assert "s.source_name = 'open-meteo-forecast'" in sql


def test_table_counts_query_names_the_four_main_tables():
    for table in ("weather_readings", "forecast_revisions", "heat_stress_results", "hajj_statistics"):
        assert table in queries.TABLE_COUNTS_SQL
