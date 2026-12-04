
import streamlit as st
import pandas as pd
import json
from pathlib import Path

from src.processing.calculate_thi import calculate_thi
from src.config import DISPLAY_TIMEZONE
from dashboard.queries import get_historical_weather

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

site = st.sidebar.selectbox(
    "Select Hajj Site",
    ["Mina", "Muzdalifah", "Arafat"]
)

st.sidebar.button("Refresh Data")

# Load sample data
if data_source == "Sample Data":

    DATA_FILE = (
        BASE_DIR / "data" / "samples"
        / f"open_meteo_historical_{site.lower()}_2024-06-01_2024-06-02.json"
    )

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
            df = get_historical_weather(conn, site.lower())

    except Exception:
        st.error(
            "Unable to retrieve data from PostgreSQL. "
            "Please check the database connection and configuration."
        )
        st.stop()

    if df.empty:
        st.warning("No historical data available for this site.")
        st.stop()

    df = df.rename(columns={
        "timestamp_utc": "Time",
        "temperature_c": "Temperature (°C)",
        "relative_humidity_pct": "Humidity (%)",
        "thi_value": "THI"
    })

    df["Time"] = (
        pd.to_datetime(df["Time"], utc=True)
        .dt.tz_convert(DISPLAY_TIMEZONE)
        .dt.tz_localize(None)
    )

    df = df[[
        "Time",
        "Temperature (°C)",
        "Humidity (%)",
        "THI"
    ]]

    st.success("Data retrieved from PostgreSQL.")
    st.caption("Weather source: Open-Meteo ERA5-Land")

# Prepare numeric columns
for column in ["Temperature (°C)", "Humidity (%)", "THI"]:
    df[column] = pd.to_numeric(df[column], errors="coerce")

if df.empty:
    st.warning("No data available.")
    st.stop()

df = df.sort_values("Time")

# Date range filter
min_date = df["Time"].min().date()
max_date = df["Time"].max().date()

date_range = st.sidebar.date_input(
    "Select Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
    key=f"date_range_{data_source}_{site}_{min_date}_{max_date}"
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
st.subheader(f"Weather Analysis - {site}")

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

if df["THI"].notna().any():
    col3.metric(
        "Average THI",
        f"{df['THI'].mean():.2f}"
    )
else:
    col3.metric("Average THI", "N/A")

# Temperature chart
st.subheader("Temperature Analysis")
st.line_chart(df.set_index("Time")[["Temperature (°C)"]])

# Humidity chart
st.subheader("Humidity Analysis")
st.line_chart(df.set_index("Time")[["Humidity (%)"]])

# THI chart
st.subheader("Temperature-Humidity Index (THI)")

if df["THI"].notna().any():
    st.line_chart(df.set_index("Time")[["THI"]])

    if df["THI"].isna().any():
        st.info("THI is missing for some weather readings.")
else:
    st.info("THI results are not available yet.")

# Weather data table
st.subheader("Weather Data")
st.dataframe(df, width="stretch")
