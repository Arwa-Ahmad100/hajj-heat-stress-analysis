
from unittest.mock import MagicMock

import pandas as pd

from dashboard.queries import (
    get_historical_weather,
    get_latest_forecast,
)


def test_get_historical_weather():
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value

    columns = [
        "timestamp_utc",
        "location_name",
        "temperature_c",
        "relative_humidity_pct",
        "thi_value",
    ]

    cursor.description = [
        MagicMock(name=column) for column in columns
    ]

    for item, column in zip(cursor.description, columns):
        item.name = column

    cursor.fetchall.return_value = [
        ("2024-06-01 12:00:00+00:00", "Mina", 35.0, 40.0, 28.235)
    ]

    df = get_historical_weather(conn, "mina")

    assert isinstance(df, pd.DataFrame)
    assert len(df) == 1
    assert list(df.columns) == columns
    assert df.iloc[0]["location_name"] == "Mina"
    assert df.iloc[0]["temperature_c"] == 35.0
    assert df.iloc[0]["thi_value"] == 28.235
    assert cursor.execute.call_args.args[1] == ("mina",)


def test_get_latest_forecast():
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value

    columns = [
        "valid_time_utc",
        "location_name",
        "temperature_c",
        "relative_humidity_pct",
        "revision",
        "thi_value",
    ]

    cursor.description = [
        MagicMock(name=column) for column in columns
    ]

    for item, column in zip(cursor.description, columns):
        item.name = column

    cursor.fetchall.return_value = [
        ("2026-12-05 12:00:00+00:00", "Arafat", 32.0, 45.0, 2, 26.706)
    ]

    df = get_latest_forecast(conn, "arafat")

    assert isinstance(df, pd.DataFrame)
    assert len(df) == 1
    assert list(df.columns) == columns
    assert df.iloc[0]["location_name"] == "Arafat"
    assert df.iloc[0]["temperature_c"] == 32.0
    assert df.iloc[0]["relative_humidity_pct"] == 45.0
    assert df.iloc[0]["revision"] == 2
    assert df.iloc[0]["thi_value"] == 26.706

    query = cursor.execute.call_args.args[0]

    assert "FROM latest_forecast_thi" in query
    assert "f.thi_value" in query
    assert cursor.execute.call_args.args[1] == ("arafat",)
