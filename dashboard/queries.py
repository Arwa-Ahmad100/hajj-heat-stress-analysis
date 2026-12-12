
"""Read-only PostgreSQL queries for the Streamlit dashboard.

Every statement is a SELECT. Values that vary are bound as parameters. No query writes to the database.
Column and view names come from sql/hajj_schema.sql and sql/migrations/002_forecast_thi_view.sql.
"""

import pandas as pd


def get_historical_weather(conn, location_key):
    """Retrieve valid historical ERA5-Land weather and THI."""

    query = """
        SELECT
            w.timestamp_utc,
            l.location_name,
            w.temperature_c,
            w.relative_humidity_pct,
            h.thi_value
        FROM weather_readings w
        JOIN locations l
            ON w.location_id = l.location_id
        JOIN weather_sources s
            ON w.source_id = s.source_id
        LEFT JOIN heat_stress_results h
            ON w.weather_id = h.weather_id
        WHERE w.is_valid = TRUE
          AND s.source_name = 'open-meteo-historical'
          AND s.model = 'era5_land'
          AND s.data_type = 'historical'
          AND l.location_key = %s
        ORDER BY w.timestamp_utc;
    """

    with conn.cursor() as cursor:
        cursor.execute(query, (location_key,))
        rows = cursor.fetchall()
        columns = [column.name for column in cursor.description]

    return pd.DataFrame(rows, columns=columns)



def get_latest_forecast(conn, location_key):
    """Retrieve the latest forecast revision and its THI."""

    query = """
        SELECT
            f.valid_time_utc,
            l.location_name,
            f.temperature_c,
            f.relative_humidity_pct,
            f.revision,
            f.thi_value
        FROM latest_forecast_thi f
        JOIN locations l
            ON f.location_id = l.location_id
        WHERE f.location_key = %s
          AND f.source_name = 'open-meteo-forecast'
          AND f.model = 'ecmwf_ifs'
        ORDER BY f.valid_time_utc;
    """

    with conn.cursor() as cursor:
        cursor.execute(query, (location_key,))
        rows = cursor.fetchall()
        columns = [column.name for column in cursor.description]

    return pd.DataFrame(rows, columns=columns)


# ---------------------------------------------------------------- redesign queries (all sites, read-only)

SITES_SQL = """
    SELECT location_key, location_name, latitude, longitude
    FROM locations
    ORDER BY location_id;
"""

HISTORICAL_ALL_SQL = """
    SELECT
        l.location_key,
        l.location_name,
        w.timestamp_utc,
        w.temperature_c,
        w.relative_humidity_pct,
        h.thi_value,
        w.retrieved_at_utc
    FROM weather_readings w
    JOIN locations l
        ON w.location_id = l.location_id
    JOIN weather_sources s
        ON w.source_id = s.source_id
    LEFT JOIN heat_stress_results h
        ON w.weather_id = h.weather_id
    WHERE w.is_valid = TRUE
      AND s.source_name = 'open-meteo-historical'
      AND s.model = 'era5_land'
      AND s.data_type = 'historical'
    ORDER BY l.location_key, w.timestamp_utc;
"""

FORECAST_LATEST_ALL_SQL = """
    SELECT
        f.location_key,
        l.location_name,
        f.valid_time_utc,
        f.revision,
        f.temperature_c,
        f.relative_humidity_pct,
        f.thi_value,
        f.forecast_retrieved_at_utc
    FROM latest_forecast_thi f
    JOIN locations l
        ON f.location_id = l.location_id
    WHERE f.source_name = 'open-meteo-forecast'
      AND f.model = 'ecmwf_ifs'
    ORDER BY f.location_key, f.valid_time_utc;
"""

SOURCE_SUMMARY_SQL = """
    SELECT
        s.source_name,
        s.model,
        s.data_type,
        COUNT(*) AS readings,
        COUNT(*) FILTER (WHERE NOT w.is_valid) AS invalid_readings,
        COUNT(*) FILTER (
            WHERE w.temperature_c IS NULL OR w.relative_humidity_pct IS NULL
        ) AS missing_measurements,
        MIN(w.timestamp_utc) AS first_timestamp_utc,
        MAX(w.timestamp_utc) AS last_timestamp_utc,
        MAX(w.retrieved_at_utc) AS last_retrieved_at_utc
    FROM weather_readings w
    JOIN weather_sources s
        ON w.source_id = s.source_id
    GROUP BY s.source_name, s.model, s.data_type
    ORDER BY s.source_name, s.model;
"""

DUPLICATE_ROWS_SQL = """
    SELECT
        (SELECT COUNT(*) FROM weather_readings)
        - (SELECT COUNT(*) FROM (
               SELECT DISTINCT location_id, source_id, timestamp_utc
               FROM weather_readings
           ) distinct_keys) AS duplicate_rows;
"""

THI_COVERAGE_SQL = """
    SELECT
        COUNT(*) AS valid_readings,
        COUNT(h.thi_value) AS readings_with_thi
    FROM weather_readings w
    LEFT JOIN heat_stress_results h
        ON h.weather_id = w.weather_id
    WHERE w.is_valid = TRUE;
"""

TABLE_COUNTS_SQL = """
    SELECT 'weather_readings' AS table_name, COUNT(*) AS row_count FROM weather_readings
    UNION ALL SELECT 'forecast_revisions', COUNT(*) FROM forecast_revisions
    UNION ALL SELECT 'heat_stress_results', COUNT(*) FROM heat_stress_results
    UNION ALL SELECT 'hajj_statistics', COUNT(*) FROM hajj_statistics;
"""

FORECAST_REVISIONS_SUMMARY_SQL = """
    SELECT
        l.location_key,
        l.location_name,
        COUNT(*) AS stored_rows,
        COUNT(DISTINCT f.valid_time_utc) AS valid_hours,
        MIN(f.valid_time_utc) AS first_valid_time_utc,
        MAX(f.valid_time_utc) AS last_valid_time_utc,
        MAX(f.revision) AS highest_revision,
        COUNT(*) FILTER (WHERE f.change_type = 'value_changed') AS value_changed_rows,
        MAX(f.first_seen_at_utc) AS last_collected_at_utc
    FROM forecast_revisions f
    JOIN locations l
        ON l.location_id = f.location_id
    JOIN weather_sources s
        ON s.source_id = f.source_id
    WHERE s.source_name = 'open-meteo-forecast'
      AND s.model = 'ecmwf_ifs'
    GROUP BY l.location_key, l.location_name
    ORDER BY l.location_key;
"""


def _fetch_frame(conn, query, params=None):
    with conn.cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
        columns = [column.name for column in cursor.description]
    return pd.DataFrame(rows, columns=columns)


def get_sites(conn):
    """Requested representative points (location_key, name, latitude, longitude)."""
    return _fetch_frame(conn, SITES_SQL)


def get_all_historical_weather(conn):
    """Valid historical ERA5-Land readings with THI, for every site."""
    return _fetch_frame(conn, HISTORICAL_ALL_SQL)


def get_all_latest_forecast(conn):
    """Latest stored forecast revision and its THI, for every site."""
    return _fetch_frame(conn, FORECAST_LATEST_ALL_SQL)


def get_source_summary(conn):
    """Row counts, invalid and missing measurements, and time range per weather source and model."""
    return _fetch_frame(conn, SOURCE_SUMMARY_SQL)


def get_duplicate_rows(conn):
    """Number of duplicate (location, source, timestamp) rows. The table's UNIQUE constraint keeps this at 0."""
    frame = _fetch_frame(conn, DUPLICATE_ROWS_SQL)
    return int(frame.iloc[0]["duplicate_rows"])


def get_thi_coverage(conn):
    """How many valid readings have a stored THI value."""
    return _fetch_frame(conn, THI_COVERAGE_SQL)


def get_table_counts(conn):
    """Row counts of the main tables."""
    return _fetch_frame(conn, TABLE_COUNTS_SQL)


def get_forecast_revisions_summary(conn):
    """Stored forecast revisions per site: hours, valid range, highest revision, last collection time."""
    return _fetch_frame(conn, FORECAST_REVISIONS_SUMMARY_SQL)
