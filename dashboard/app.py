
import streamlit as st
import pandas as pd
import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from src.processing.calculate_thi import calculate_thi
from src.config import DISPLAY_TIMEZONE
from dashboard.queries import (
    get_historical_weather,
    get_latest_forecast
)

st.set_page_config(
    page_title="Hajj Heat Stress Analysis",
    page_icon="🌡️",
    layout="wide"
)

st.title("🌡️ Hajj Heat Stress Analysis")
st.write("Weather analysis for Mina, Muzdalifah, and Arafat")

BASE_DIR = Path(__file__).resolve().parent.parent

# Dashboard filters
st.sidebar.header("Dashboard Filters")

data_source = st.sidebar.selectbox(
    "Data Source",
    ["Sample Data", "PostgreSQL"]
)

data_type = st.sidebar.radio(
    "Data Type",
    ["Historical", "Forecast"]
)

site = st.sidebar.selectbox(
    "Select Hajj Site",
    ["Mina", "Muzdalifah", "Arafat"]
)

st.sidebar.divider()
st.sidebar.subheader("Data Refresh Settings")

auto_refresh = st.sidebar.checkbox(
    "Enable Auto Refresh",
    value=False
)

refresh_interval = None

if auto_refresh:
    refresh_seconds = st.sidebar.selectbox(
        "Refresh Interval (seconds)",
        [15, 30, 60],
        index=1
    )

    refresh_interval = f"{refresh_seconds}s"

    st.sidebar.success(
        f"Auto refresh every {refresh_seconds} seconds"
    )

st.sidebar.button("Refresh Data")

@st.fragment(run_every=refresh_interval)
def render_dashboard():

    last_refresh = datetime.now(
        ZoneInfo(DISPLAY_TIMEZONE)
    )

    st.caption(
        f"Last dashboard refresh: "
        f"{last_refresh:%Y-%m-%d %H:%M:%S}"
        " (Saudi Arabia time)"
    )

    # Load sample data
    if data_source == "Sample Data":

        if data_type == "Historical":
            filename = (
                f"open_meteo_historical_{site.lower()}"
                "_2024-06-01_2024-06-02.json"
            )
        else:
            filename = (
                f"open_meteo_forecast_ecmwf_ifs_"
                f"{site.lower()}_sample.json"
            )

        DATA_FILE = BASE_DIR / "data" / "samples" / filename

        if not DATA_FILE.exists():
            st.error(f"File not found: {DATA_FILE.name}")
            st.stop()

        with open(DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        hourly = data["response"]["hourly"]

        df = pd.DataFrame({
            "Time": pd.to_datetime(hourly["time"], utc=True)
                    .tz_convert(DISPLAY_TIMEZONE)
                    .tz_localize(None),
            "Temperature (°C)": hourly["temperature_2m"],
            "Humidity (%)": hourly["relative_humidity_2m"]
        })

        if data_type == "Historical":

            df["THI"] = df.apply(
                lambda row: calculate_thi(
                    row["Temperature (°C)"],
                    row["Humidity (%)"]
                ),
                axis=1
            )

            st.warning(
                "This is technical sample data for testing the dashboard, "
                "not actual Hajj-season data."
            )

            st.caption("Weather source: Open-Meteo ERA5-Land")

        else:

            st.warning(
                "This is a saved forecast sample, "
                "not a live weather forecast."
            )

            st.caption("Weather source: Open-Meteo ECMWF IFS")

            retrieved_at = data.get("metadata", {}).get(
                "retrieved_at_utc"
            )

            if retrieved_at:
                retrieved_local = (
                    pd.to_datetime(retrieved_at, utc=True)
                    .tz_convert(DISPLAY_TIMEZONE)
                )

                st.caption(
                    "Forecast retrieved at: "
                    f"{retrieved_local:%Y-%m-%d %H:%M} "
                    "(Saudi Arabia time)"
                )

    # Load PostgreSQL data
    else:

        try:
            from src.database.connection import connect

        except ImportError:
            st.warning(
                "Database integration is not available yet. "
                "Please select Sample Data."
            )
            st.stop()

        try:
            with connect() as conn:
                conn.read_only = True

                if data_type == "Historical":
                    df = get_historical_weather(
                        conn, site.lower()
                    )
                else:
                    df = get_latest_forecast(
                        conn, site.lower()
                    )

        except Exception:
            st.error(
                "Unable to retrieve data from PostgreSQL. "
                "Please check the database connection and configuration."
            )
            st.stop()

        if df.empty:
            st.warning("No data available for this site.")
            st.stop()

        if data_type == "Historical":

            df = df.rename(columns={
                "timestamp_utc": "Time",
                "temperature_c": "Temperature (°C)",
                "relative_humidity_pct": "Humidity (%)",
                "thi_value": "THI"
            })

            df = df[[
                "Time",
                "Temperature (°C)",
                "Humidity (%)",
                "THI"
            ]]

            st.caption("Weather source: Open-Meteo ERA5-Land")

        else:

            df = df.rename(columns={
                "valid_time_utc": "Time",
                "temperature_c": "Temperature (°C)",
                "relative_humidity_pct": "Humidity (%)",
                "revision": "Forecast Revision"
            })

            df = df[[
                "Time",
                "Temperature (°C)",
                "Humidity (%)",
                "Forecast Revision"
            ]]

            st.caption("Weather source: Open-Meteo ECMWF IFS")
            st.caption(
                "Latest stored forecast revisions. "
                "Model run time is not reported by the API."
            )

        df["Time"] = (
            pd.to_datetime(df["Time"], utc=True)
            .dt.tz_convert(DISPLAY_TIMEZONE)
            .dt.tz_localize(None)
        )

        st.success("Data retrieved from PostgreSQL.")

    # Prepare numeric columns
    numeric_columns = [
        "Temperature (°C)",
        "Humidity (%)"
    ]

    if data_type == "Historical":
        numeric_columns.append("THI")

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column], errors="coerce"
        )

    if df.empty:
        st.warning("No data available.")
        st.stop()

    df = df.sort_values("Time")

    # Date range filter
    min_date = df["Time"].min().date()
    max_date = df["Time"].max().date()

    date_range = st.date_input(
        "Select Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        key=(
            f"date_range_{data_source}_{data_type}_"
            f"{site}_{min_date}_{max_date}"
        )
    )

    if len(date_range) != 2:
        st.info("Please select a start and end date.")
        st.stop()

    start_date, end_date = date_range

    df = df[
        (df["Time"].dt.date >= start_date) &
        (df["Time"].dt.date <= end_date)
    ]

    if df.empty:
        st.warning("No data available for the selected period.")
        st.stop()

    # Dashboard overview
    st.subheader(f"{data_type} Weather Analysis - {site}")

    st.caption(
        "All timestamps are displayed in Saudi Arabia time (UTC+3)."
    )

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Average Temperature",
        f"{df['Temperature (°C)'].mean():.1f} °C"
    )

    col2.metric(
        "Average Humidity",
        f"{df['Humidity (%)'].mean():.1f} %"
    )

    if data_type == "Historical":

        if df["THI"].notna().any():
            col3.metric(
                "Average THI",
                f"{df['THI'].mean():.2f}"
            )
        else:
            col3.metric("Average THI", "N/A")

    else:

        col3.metric(
            "Maximum Forecast Temperature",
            f"{df['Temperature (°C)'].max():.1f} °C"
        )

    # Temperature chart
    st.subheader(f"{data_type} Temperature Analysis")
    st.line_chart(
        df.set_index("Time")[["Temperature (°C)"]]
    )

    # Humidity chart
    st.subheader(f"{data_type} Humidity Analysis")
    st.line_chart(
        df.set_index("Time")[["Humidity (%)"]]
    )

    # THI chart for historical data
    if data_type == "Historical":

        st.subheader("Temperature-Humidity Index (THI)")

        if df["THI"].notna().any():
            st.line_chart(df.set_index("Time")[["THI"]])

            if df["THI"].isna().any():
                st.info("THI is missing for some weather readings.")
        else:
            st.info("THI results are not available yet.")

    # Weather data table
    st.subheader(f"{data_type} Weather Data")
    st.dataframe(df, width="stretch")
render_dashboard()
