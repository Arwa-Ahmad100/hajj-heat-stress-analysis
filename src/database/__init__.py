"""PostgreSQL connection and loading (Member 2).

Status: WRITTEN, tested by tests/test_database_connection.py, tests/test_database_loaders.py
(offline) and tests/test_database_integration.py (needs TEST_DATABASE_URL).

Usage from other modules:

    from src.database import connect, sync_reference_rows, upsert_weather_readings
    from src.ingestion.open_meteo_historical import parse_hourly

    records = parse_hourly(body, location, retrieved_at_utc, model="era5_land")
    with connect() as conn:                 # DATABASE_URL from the environment
        sync_reference_rows(conn)           # locations, seasons, weather sources
        result = upsert_weather_readings(conn, records)
        print(result.inserted, result.updated, result.unchanged)

Schema: sql/hajj_schema.sql. Command line: python -m src.database.load --help
"""

from src.database.connection import DatabaseConfigError, connect, database_url, redact_url
from src.database.loaders import (
    LoadError,
    LoadResult,
    read_weather_csv,
    sync_reference_rows,
    upsert_hajj_statistics,
    upsert_weather_readings,
)

__all__ = [
    "DatabaseConfigError",
    "LoadError",
    "LoadResult",
    "connect",
    "database_url",
    "read_weather_csv",
    "redact_url",
    "sync_reference_rows",
    "upsert_hajj_statistics",
    "upsert_weather_readings",
]
