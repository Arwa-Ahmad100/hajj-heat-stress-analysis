"""Integration tests for src/database against a real PostgreSQL server.

Skipped unless TEST_DATABASE_URL is set. It is deliberately NOT DATABASE_URL, so the tests
cannot write into the project database by accident.

Isolation: each test creates its own schema (test_<random>), builds sql/hajj_schema.sql inside
it, and drops only that schema afterwards. Tables in other schemas, including public, are not
read or changed.

Example (PowerShell):
    $env:TEST_DATABASE_URL = "postgresql://USER:PASSWORD@localhost:5432/hajj_test"
    .venv\\Scripts\\python.exe -m pytest tests/test_database_integration.py
"""

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import psycopg
import pytest

from src.database import load as cli
from src.database import loaders as db
from src.ingestion import gastat_hajj

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_SQL = ROOT / "sql" / "hajj_schema.sql"
WEATHER_CSV = ROOT / "data" / "samples" / "hajj_1446_era5_land_arafah_day_sample.csv"
HANDOFF_CSV = ROOT / "data" / "samples" / "handoff" / "historical_readings_1446_arafah_day.csv"
GASTAT_CSV = ROOT / "data" / "samples" / "gastat_hajj_statistics.csv"

TEST_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def schema():
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(TEST_URL, autocommit=True) as admin:
        admin.execute(f'CREATE SCHEMA "{name}"')
    try:
        yield name
    finally:
        with psycopg.connect(TEST_URL, autocommit=True) as admin:
            admin.execute(f'DROP SCHEMA "{name}" CASCADE')


def url_for(schema_name):
    separator = "&" if "?" in TEST_URL else "?"
    return f"{TEST_URL}{separator}options={quote(f'-csearch_path={schema_name}')}"


@pytest.fixture
def conn(schema):
    with psycopg.connect(url_for(schema), autocommit=True) as c:
        c.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        db.sync_reference_rows(c)
        yield c


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_reference_rows_come_from_ingestion_modules_and_are_idempotent(conn):
    db.sync_reference_rows(conn)
    assert count(conn, "locations") == 3
    assert count(conn, "hajj_seasons") == 3
    assert count(conn, "weather_sources") == 4
    row = conn.execute(
        "SELECT local_start, local_end_inclusive, day_of_arafah, gregorian_year FROM hajj_seasons "
        "WHERE season_key = '1446'"
    ).fetchone()
    assert [str(v) for v in row] == ["2025-06-04", "2025-06-09", "2025-06-05", "2025"]


def test_weather_sample_loads_once_and_reruns_change_nothing(conn):
    rows = db.read_weather_csv(WEATHER_CSV)
    assert db.upsert_weather_readings(conn, rows) == db.LoadResult(inserted=72)
    assert db.upsert_weather_readings(conn, rows) == db.LoadResult(unchanged=72)
    assert count(conn, "weather_readings") == 72
    stored = conn.execute(
        "SELECT w.temperature_c, w.relative_humidity_pct, w.dhu_al_hijjah_day, h.season_key, s.model "
        "FROM weather_readings w JOIN locations l USING (location_id) "
        "JOIN weather_sources s USING (source_id) JOIN hajj_seasons h USING (season_id) "
        "WHERE l.location_key = 'arafat' AND w.timestamp_utc = '2025-06-04T21:00:00+00:00'"
    ).fetchone()
    assert (float(stored[0]), float(stored[1]), stored[2], stored[3], stored[4]) == (31.2, 41.0, 9, "1446", "era5_land")


def test_handoff_sample_loads_once_and_keeps_both_elevation_meanings(conn):
    rows = db.read_weather_csv(HANDOFF_CSV)
    assert db.upsert_weather_readings(conn, rows) == db.LoadResult(inserted=144)
    assert db.upsert_weather_readings(conn, rows) == db.LoadResult(unchanged=144)
    assert count(conn, "weather_readings") == 144
    era5 = conn.execute(
        "SELECT COUNT(*), COUNT(elevation_used_for_downscaling_m), COUNT(elevation_reported_m) FROM weather_readings "
        "JOIN weather_sources USING (source_id) WHERE model = 'era5_land'"
    ).fetchone()
    assert era5 == (72, 72, 0)
    nasa = conn.execute(
        "SELECT COUNT(*), COUNT(elevation_used_for_downscaling_m), COUNT(elevation_reported_m), "
        "MIN(elevation_reported_m), MAX(elevation_reported_m) FROM weather_readings "
        "JOIN weather_sources USING (source_id) WHERE model = 'merra2'"
    ).fetchone()
    assert (nasa[0], nasa[1], nasa[2]) == (72, 0, 72)
    assert float(nasa[3]) == float(nasa[4]) == 592.96


def test_changed_value_updates_only_that_row(conn):
    rows = db.read_weather_csv(WEATHER_CSV)
    db.upsert_weather_readings(conn, rows)
    rows[0] = {**rows[0], "temperature_c": "31.5"}
    assert db.upsert_weather_readings(conn, rows) == db.LoadResult(updated=1, unchanged=71)
    assert count(conn, "weather_readings") == 72


def test_two_models_for_the_same_hour_are_two_rows(conn):
    t = datetime(2025, 6, 5, 9, tzinfo=timezone.utc)
    base = {"location_key": "mina", "source": "open-meteo-historical", "data_type": "historical",
            "timestamp_utc": t, "temperature_c": 39.1, "relative_humidity_pct": 10, "is_valid": True,
            "quality_issues": [], "retrieved_at_utc": t}
    result = db.upsert_weather_readings(conn, [{**base, "model": "era5_land"}, {**base, "model": "ecmwf_ifs"}])
    assert result == db.LoadResult(inserted=2)


def test_invalid_record_is_stored_with_flags(conn):
    t = datetime(2025, 6, 5, 9, tzinfo=timezone.utc)
    record = {"location_key": "mina", "source": "nasa-power", "model": "merra2", "data_type": "historical",
              "timestamp_utc": t, "temperature_c": 39.0, "relative_humidity_pct": None, "is_valid": False,
              "quality_issues": ["relative_humidity_pct: fill value -999.0"], "elevation_reported_m": 592.96,
              "retrieved_at_utc": t}
    db.upsert_weather_readings(conn, [record])
    row = conn.execute("SELECT relative_humidity_pct, is_valid, quality_issues, elevation_reported_m "
                       "FROM weather_readings").fetchone()
    assert row[0] is None and row[1] is False
    assert row[2] == ["relative_humidity_pct: fill value -999.0"]
    assert float(row[3]) == 592.96


def test_failed_batch_writes_nothing(conn):
    rows = db.read_weather_csv(WEATHER_CSV)
    rows[-1] = {**rows[-1], "location_key": "jamarat"}
    with pytest.raises(db.LoadError, match="unknown location_key"):
        db.upsert_weather_readings(conn, rows)
    assert count(conn, "weather_readings") == 0


def test_gastat_statistics_load_once_and_totals_add_up(conn):
    records = gastat_hajj.read_csv(GASTAT_CSV)
    assert db.upsert_hajj_statistics(conn, records) == db.LoadResult(inserted=15)
    assert db.upsert_hajj_statistics(conn, records) == db.LoadResult(unchanged=15)
    changed = [dict(r) for r in records]
    changed[0]["human_review"] = "checked against the source by Member 2"
    assert db.upsert_hajj_statistics(conn, changed) == db.LoadResult(updated=1, unchanged=14)
    mismatches = conn.execute(
        """
        SELECT h.season_key FROM hajj_statistics s JOIN hajj_seasons h USING (season_id)
        GROUP BY h.season_key
        HAVING SUM(metric_value) FILTER (WHERE metric_code IN ('internal_pilgrims', 'external_pilgrims'))
                 <> SUM(metric_value) FILTER (WHERE metric_code = 'total_pilgrims')
            OR SUM(metric_value) FILTER (WHERE metric_code IN ('male_pilgrims', 'female_pilgrims'))
                 <> SUM(metric_value) FILTER (WHERE metric_code = 'total_pilgrims')
        """
    ).fetchall()
    assert mismatches == []
    sources = conn.execute("SELECT official_source_id, metric_context_sources FROM hajj_statistics "
                           "ORDER BY statistic_id LIMIT 1").fetchone()
    assert sources[0] == records[0]["source_id"]
    assert sources[1] == records[0]["metric_context_sources"]


def test_command_line_loads_and_is_idempotent(schema, conn, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", url_for(schema))
    args = ["--weather-csv", str(WEATHER_CSV), "--gastat-csv", str(GASTAT_CSV)]
    assert cli.main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert [f["inserted"] for f in first["files"]] == [72, 15]
    assert cli.main(args) == 0
    second = json.loads(capsys.readouterr().out)
    assert [f["unchanged"] for f in second["files"]] == [72, 15]
    password = psycopg.conninfo.conninfo_to_dict(TEST_URL).get("password")
    if password:
        assert password not in json.dumps(first)
