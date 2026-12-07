
"""Read-only PostgreSQL queries for the Streamlit dashboard."""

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
