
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

# Page configuration
st.set_page_config(
    page_title="Hajj Heat Stress Analysis",
    page_icon="🌡️",
    layout="wide"
)

st.title("🌡️ Hajj Heat Stress Analysis")
st.write("Weather analysis for Mina, Muzdalifah, and Arafat")

BASE_DIR = Path(__file__).resolve().parent.parent

SITES = ["Mina", "Muzdalifah", "Arafat"]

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

view_mode = st.sidebar.radio(
    "Dashboard View",
    ["Single Site", "Site Comparison"]
)

if view_mode == "Single Site":
    site = st.sidebar.selectbox(
        "Select Hajj Site",
        SITES
    )
else:
    site = None

# Refresh settings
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


# Load sample data
def load_sample_data(location):

    if data_type == "Historical":
        filename = (
            f"open_meteo_historical_{location.lower()}"
            "_2024-06-01_2024-06-02.json"
        )
    else:
        filename = (
            f"open_meteo_forecast_ecmwf_ifs_"
            f"{location.lower()}_sample.json"
        )

    file_path = BASE_DIR / "data" / "samples" / filename

    if not file_path.exists():
        st.warning(f"Sample data not found for {location}.")
        return pd.DataFrame(), {}

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    hourly = data["response"]["hourly"]

    df = pd.DataFrame({
        "Time": hourly["time"],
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

    metadata = data.get("metadata", {})

    return df, metadata


# Load PostgreSQL data
def load_database_data(conn, location):

    if data_type == "Historical":

        df = get_historical_weather(
            conn, location.lower()
        )

        df = df.rename(columns={
            "timestamp_utc": "Time",
            "temperature_c": "Temperature (°C)",
            "relative_humidity_pct": "Humidity (%)",
            "thi_value": "THI"
        })

        columns = [
            "Time",
            "Temperature (°C)",
            "Humidity (%)",
            "THI"
        ]

    else:

        df = get_latest_forecast(
            conn, location.lower()
        )

        df = df.rename(columns={
            "valid_time_utc": "Time",
            "temperature_c": "Temperature (°C)",
            "relative_humidity_pct": "Humidity (%)",
            "revision": "Forecast Revision"
        })

        columns = [
            "Time",
            "Temperature (°C)",
            "Humidity (%)",
            "Forecast Revision"
        ]

    if df.empty:
        return pd.DataFrame()

    return df[columns].copy()


# Prepare weather data
def prepare_data(df, location):

    if df.empty:
        return df

    df = df.copy()

    df["Time"] = (
        pd.to_datetime(
            df["Time"],
            utc=True,
            errors="coerce"
        )
        .dt.tz_convert(DISPLAY_TIMEZONE)
        .dt.tz_localize(None)
    )

    numeric_columns = [
        "Temperature (°C)",
        "Humidity (%)"
    ]

    if data_type == "Historical":
        numeric_columns.append("THI")

    for column in numeric_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    df = df.dropna(subset=["Time"])

    df["Site"] = location

    return df.sort_values("Time")


# Display data source information
def show_source_information(metadata_by_site):

    if data_source == "Sample Data":

        if data_type == "Historical":

            st.warning(
                "This is technical sample data for testing "
                "the dashboard, not actual Hajj-season data."
            )

        else:

            st.warning(
                "This is saved forecast sample data, "
                "not a live weather forecast."
            )

    else:

        st.success("Data retrieved from PostgreSQL.")

    if data_type == "Historical":

        st.caption(
            "Weather source: Open-Meteo ERA5-Land"
        )

    else:

        st.caption(
            "Weather source: Open-Meteo ECMWF IFS"
        )

        st.caption(
            "Model run time is not reported by the API."
        )

        if data_source == "Sample Data":

            for location, metadata in metadata_by_site.items():

                retrieved_at = metadata.get(
                    "retrieved_at_utc"
                )

                if retrieved_at:

                    retrieved_local = (
                        pd.to_datetime(
                            retrieved_at,
                            utc=True
                        )
                        .tz_convert(DISPLAY_TIMEZONE)
                    )

                    st.caption(
                        f"{location} forecast retrieved at: "
                        f"{retrieved_local:%Y-%m-%d %H:%M} "
                        "(Saudi Arabia time)"
                    )

        else:

            st.caption(
                "Latest stored forecast revisions."
            )

    st.caption(
        "All timestamps are displayed in "
        "Saudi Arabia time (UTC+3)."
    )

    st.caption(
        "Weather values represent modeled grid cells, "
        "not direct station measurements."
    )


# Date range filter
def filter_by_date(df):

    if df.empty:
        return df

    min_date = df["Time"].min().date()
    max_date = df["Time"].max().date()

    date_range = st.date_input(
        "Select Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        key=(
            f"date_range_{data_source}_{data_type}_"
            f"{view_mode}_{site}_{min_date}_{max_date}"
        )
    )

    if len(date_range) != 2:

        st.info(
            "Please select a start and end date."
        )

        return None

    start_date, end_date = date_range

    filtered_df = df[
        (df["Time"].dt.date >= start_date) &
        (df["Time"].dt.date <= end_date)
    ]

    return filtered_df


# Format metric values
def format_metric(value, decimals, unit=""):

    if pd.isna(value):
        return "N/A"

    return f"{value:.{decimals}f}{unit}"


# Single-site dashboard
def render_single_site(df):

    st.subheader(
        f"{data_type} Weather Analysis - {site}"
    )

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Average Temperature",
        format_metric(
            df["Temperature (°C)"].mean(),
            1,
            " °C"
        )
    )

    col2.metric(
        "Average Humidity",
        format_metric(
            df["Humidity (%)"].mean(),
            1,
            " %"
        )
    )

    if data_type == "Historical":

        col3.metric(
            "Average THI",
            format_metric(
                df["THI"].mean(),
                2
            )
        )

    else:

        col3.metric(
            "Maximum Forecast Temperature",
            format_metric(
                df["Temperature (°C)"].max(),
                1,
                " °C"
            )
        )

    # Temperature chart
    st.subheader(
        f"{data_type} Temperature Analysis"
    )

    st.line_chart(
        df.set_index("Time")[["Temperature (°C)"]]
    )

    # Humidity chart
    st.subheader(
        f"{data_type} Humidity Analysis"
    )

    st.line_chart(
        df.set_index("Time")[["Humidity (%)"]]
    )

    # Historical THI chart
    if data_type == "Historical":

        st.subheader(
            "Temperature-Humidity Index (THI)"
        )

        if df["THI"].notna().any():

            st.line_chart(
                df.set_index("Time")[["THI"]]
            )

            if df["THI"].isna().any():

                st.info(
                    "THI is missing for some weather readings."
                )

        else:

            st.info(
                "THI results are not available yet."
            )

    # Weather data table
    st.subheader(
        f"{data_type} Weather Data"
    )

    st.dataframe(
        df.drop(columns=["Site"]),
        width="stretch"
    )


# Site comparison dashboard
def render_site_comparison(df):

    st.subheader(
        f"{data_type} Site Comparison"
    )

    st.write(
        "Compare weather conditions across "
        "Mina, Muzdalifah, and Arafat."
    )

    if data_type == "Historical":

        st.info(
            "Mina and Muzdalifah may share the same "
            "ERA5-Land weather-model grid cell, "
            "resulting in identical values."
        )

    available_sites = df["Site"].unique()

    missing_sites = [
        location for location in SITES
        if location not in available_sites
    ]

    if missing_sites:

        st.warning(
            "No data for the selected period: "
            + ", ".join(missing_sites)
        )

    # Summary table
    st.subheader("Site Summary")

    columns = [
        "Temperature (°C)",
        "Humidity (%)"
    ]

    if data_type == "Historical":
        columns.append("THI")

    summary = df.groupby("Site")[columns].mean()

    summary = summary.rename(columns={
        "Temperature (°C)": "Average Temperature (°C)",
        "Humidity (%)": "Average Humidity (%)",
        "THI": "Average THI"
    })

    st.caption(
        "Averages are based on available readings "
        "within the selected date range."
    )

    st.dataframe(
        summary.round(2),
        width="stretch"
    )

    # Temperature comparison
    st.subheader("Temperature Comparison")

    st.line_chart(
        df,
        x="Time",
        y="Temperature (°C)",
        color="Site"
    )

    # Humidity comparison
    st.subheader("Humidity Comparison")

    st.line_chart(
        df,
        x="Time",
        y="Humidity (%)",
        color="Site"
    )

    # THI comparison
    if data_type == "Historical":

        st.subheader("THI Comparison")

        if df["THI"].notna().any():

            st.line_chart(
                df,
                x="Time",
                y="THI",
                color="Site"
            )

            if df["THI"].isna().any():

                st.info(
                    "THI is missing for some weather readings."
                )

        else:

            st.info(
                "THI results are not available yet."
            )

    # Comparison data table
    st.subheader("Comparison Data")

    st.dataframe(
        df,
        width="stretch"
    )


# Main dashboard with automatic refresh
@st.fragment(run_every=refresh_interval)
def render_dashboard():

    last_refresh = datetime.now(
        ZoneInfo(DISPLAY_TIMEZONE)
    )

    st.caption(
        f"Last dashboard refresh: "
        f"{last_refresh:%Y-%m-%d %H:%M:%S} "
        "(Saudi Arabia time)"
    )

    if view_mode == "Single Site":
        selected_sites = [site]
    else:
        selected_sites = SITES

    frames = []
    metadata_by_site = {}

    # Read sample files
    if data_source == "Sample Data":

        for location in selected_sites:

            df, metadata = load_sample_data(
                location
            )

            if df.empty:
                continue

            df = prepare_data(
                df, location
            )

            if not df.empty:

                frames.append(df)

                metadata_by_site[location] = metadata

    # Read PostgreSQL
    else:

        try:

            from src.database.connection import connect

        except ImportError:

            st.warning(
                "Database integration is not available yet. "
                "Please select Sample Data."
            )

            return

        try:

            with connect() as conn:

                conn.read_only = True

                for location in selected_sites:

                    df = load_database_data(
                        conn, location
                    )

                    if df.empty:
                        continue

                    df = prepare_data(
                        df, location
                    )

                    if not df.empty:
                        frames.append(df)

        except Exception:

            st.error(
                "Unable to retrieve data from PostgreSQL. "
                "Please check the database connection "
                "and configuration."
            )

            return

    # Combine available data
    if not frames:

        st.warning(
            "No weather data available."
        )

        return

    df = pd.concat(
        frames,
        ignore_index=True
    ).sort_values("Time")

    # Source information
    show_source_information(
        metadata_by_site
    )

    # Apply date filter
    df = filter_by_date(df)

    if df is None:
        return

    if df.empty:

        st.warning(
            "No data available for the selected period."
        )

        return

    # Display selected dashboard view
    if view_mode == "Single Site":

        render_single_site(df)

    else:

        render_site_comparison(df)


render_dashboard()
