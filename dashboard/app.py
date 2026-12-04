
import streamlit as st
import pandas as pd
import json
from pathlib import Path

from src.processing.calculate_thi import calculate_thi
from src.config import DISPLAY_TIMEZONE

st.set_page_config(
    page_title="Hajj Heat Stress Analysis",
    page_icon="🌡️",
    layout="wide"
)

st.title("🌡️ Hajj Heat Stress Analysis")
st.write("Weather analysis for Mina, Muzdalifah, and Arafat")

BASE_DIR = Path(__file__).resolve().parent.parent

st.sidebar.header("Dashboard Filters")

site = st.sidebar.selectbox(
    "Select Hajj Site",
    ["Mina", "Muzdalifah", "Arafat"]
)

DATA_FILE = (
    BASE_DIR / "data" / "samples"
    / f"open_meteo_historical_{site.lower()}_2024-06-01_2024-06-02.json"
)

if DATA_FILE.exists():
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

    min_date = df["Time"].min().date()
    max_date = df["Time"].max().date()

    date_range = st.sidebar.date_input(
        "Select Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date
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

    st.warning(
        "This is technical sample data for testing the dashboard, "
        "not actual Hajj-season data."
    )

    st.subheader(f"Weather Analysis - {site}")
    st.caption("All timestamps are displayed in Saudi Arabia time (UTC+3).")

    col1, col2, col3 = st.columns(3)

    col1.metric("Average Temperature", f"{df['Temperature (°C)'].mean():.1f} °C")
    col2.metric("Average Humidity", f"{df['Humidity (%)'].mean():.1f} %")
    col3.metric("Average THI", f"{df['THI'].mean():.2f}")

    st.subheader("Temperature Analysis")
    st.line_chart(df.set_index("Time")[["Temperature (°C)"]])

    st.subheader("Humidity Analysis")
    st.line_chart(df.set_index("Time")[["Humidity (%)"]])

    st.subheader("Temperature-Humidity Index (THI)")
    st.line_chart(df.set_index("Time")[["THI"]])

    st.subheader("Weather Data")
    st.dataframe(df, use_container_width=True)

else:
    st.error(f"File not found: {DATA_FILE.name}")
