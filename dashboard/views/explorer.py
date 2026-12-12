"""Page 5: Data Explorer. Filter the stored readings or forecasts and download the result as CSV."""

import pandas as pd
import streamlit as st

from dashboard import analysis, components, data

HISTORY_LABEL = "Historical (ERA5-Land)"
FORECAST_LABEL = "Forecast (ECMWF IFS, latest revision)"


def _table(readings: pd.DataFrame, dataset: str) -> pd.DataFrame:
    if dataset == HISTORY_LABEL:
        out = pd.DataFrame({
            "Site": readings["site"],
            "Time (Saudi time)": readings["time"].dt.strftime("%Y-%m-%d %H:%M"),
            "Temperature (°C)": readings["temperature_c"],
            "Relative humidity (%)": readings["relative_humidity_pct"],
            "THI (°C)": readings["thi_value"],
            "Source": "open-meteo-historical / era5_land",
            "Collected at (UTC)": readings["retrieved_at_utc"].map(
                lambda t: pd.Timestamp(t).tz_convert("UTC").strftime("%Y-%m-%d %H:%M") if pd.notna(t) else ""
            ),
        })
    else:
        out = pd.DataFrame({
            "Site": readings["site"],
            "Valid time (Saudi time)": readings["time"].dt.strftime("%Y-%m-%d %H:%M"),
            "Temperature (°C)": readings["temperature_c"],
            "Relative humidity (%)": readings["relative_humidity_pct"],
            "THI (°C)": readings["thi_value"],
            "Revision": readings["revision"].astype("Int64"),
            "Source": "open-meteo-forecast / ecmwf_ifs",
            "First collected (UTC)": readings["forecast_retrieved_at_utc"].map(
                lambda t: pd.Timestamp(t).tz_convert("UTC").strftime("%Y-%m-%d %H:%M") if pd.notna(t) else ""
            ),
        })
    return out.reset_index(drop=True)


def render() -> None:
    components.page_header(
        "Data Explorer",
        "Filter the stored weather data by site, dataset, date and value, then download the result.",
    )

    dataset = st.radio("Dataset", [HISTORY_LABEL, FORECAST_LABEL], horizontal=True, key="explorer_dataset")
    try:
        raw = data.historical() if dataset == HISTORY_LABEL else data.forecast()
    except data.DataUnavailable as exc:
        components.database_error(str(exc))
        return

    if raw.empty:
        st.info("No stored records for this dataset yet.")
        return

    readings = analysis.prepare_history(raw) if dataset == HISTORY_LABEL else analysis.prepare_forecast(raw)
    sites = analysis.ordered_sites(readings)

    left, right = st.columns(2)
    with left:
        chosen_sites = st.multiselect("Sites", sites, default=sites, key="explorer_sites")
        first_day, last_day = readings["date"].min(), readings["date"].max()
        chosen_dates = st.date_input(
            "Date range (Saudi Arabia date)", value=(first_day, last_day),
            min_value=first_day, max_value=last_day, key="explorer_dates",
        )
    with right:
        thi = readings["thi_value"].dropna()
        if thi.empty:
            thi_range = None
            st.caption("No THI values in this dataset; the THI filter is not available.")
        else:
            thi_low, thi_high = float(thi.min()), float(thi.max())
            thi_range = st.slider(
                "THI range (°C). Rows without THI are kept.", thi_low, thi_high, (thi_low, thi_high),
                step=0.1, key="explorer_thi",
            )
        temperature = readings["temperature_c"].dropna()
        if temperature.empty:
            temp_range = None
        else:
            temp_low, temp_high = float(temperature.min()), float(temperature.max())
            temp_range = st.slider(
                "Temperature range (°C). Rows without temperature are kept.",
                temp_low, temp_high, (temp_low, temp_high), step=0.1, key="explorer_temperature",
            )

    if not isinstance(chosen_dates, (tuple, list)) or len(chosen_dates) != 2:
        st.info("Select a start and an end date.")
        return
    if not chosen_sites:
        st.info("Select at least one site.")
        return

    filtered = analysis.filter_dates(readings, chosen_dates[0], chosen_dates[1])
    filtered = filtered[filtered["site"].isin(chosen_sites)]
    if temp_range is not None:
        filtered = filtered[filtered["temperature_c"].between(temp_range[0], temp_range[1]) | filtered["temperature_c"].isna()]
    if thi_range is not None:
        filtered = filtered[filtered["thi_value"].between(thi_range[0], thi_range[1]) | filtered["thi_value"].isna()]

    table = _table(filtered, dataset)
    components.note(f"{len(table):,} rows match the filters.")
    if table.empty:
        st.info("No rows match these filters.")
    else:
        st.dataframe(table, width="stretch", hide_index=True)
        csv = table.to_csv(index=False).encode("utf-8-sig")
        file_stem = "historical_thi" if dataset == HISTORY_LABEL else "forecast_thi"
        st.download_button(
            "Download filtered rows (CSV)", csv, file_name=f"{file_stem}_filtered.csv", mime="text/csv",
        )

    with st.expander("Technical details"):
        st.markdown(
            "- **THI formula:** THI = Ta − 0.55 × (1 − 0.01 × RH) × (Ta − 14.5), Ta in °C, RH in %. "
            "Giles et al. (1990) form of Thom (1959). The database stores the value; the dashboard does not recalculate it.\n"
            "- **Tables read:** `weather_readings`, `heat_stress_results` (historical); `latest_forecast_thi` (forecast).\n"
            "- **Timestamps:** stored in UTC. Shown in Saudi Arabia time (UTC+3).\n"
            "- **Values:** modelled grid-cell values, not station measurements. THI is not WBGT."
        )
