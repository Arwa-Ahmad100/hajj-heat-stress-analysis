"""Page 2: Site Intelligence. Site map, comparison, hourly patterns, heatmap and grid-cell caveats."""

import pandas as pd
import streamlit as st

from dashboard import analysis, charts, components, data
from dashboard.theme import MUTED_TEXT


def _comparison_table(period: pd.DataFrame, peaks: pd.DataFrame) -> pd.DataFrame:
    context = period.groupby("site").agg(
        mean_temperature=("temperature_c", "mean"),
        mean_humidity=("relative_humidity_pct", "mean"),
    )
    table = peaks.set_index("site").join(context, how="outer").reset_index()
    highest = table["peak_thi"].max()
    table["difference_from_highest"] = highest - table["peak_thi"]
    table["peak_time"] = table["peak_time"].map(lambda t: f"{t:%d %b %Y %H:%M}" if pd.notna(t) else "")
    table = table.rename(columns={
        "site": "Site",
        "peak_thi": "Peak THI (°C)",
        "peak_time": "Peak time (Saudi time)",
        "mean_thi": "Mean THI (°C)",
        "hours_with_thi": "Hours with THI",
        "mean_temperature": "Mean temperature (°C)",
        "mean_humidity": "Mean relative humidity (%)",
        "difference_from_highest": "Gap to highest peak (°C)",
    })
    order = ["Site", "Peak THI (°C)", "Gap to highest peak (°C)", "Peak time (Saudi time)",
             "Mean THI (°C)", "Mean temperature (°C)", "Mean relative humidity (%)", "Hours with THI"]
    return table[order].round(2)


def render() -> None:
    components.page_header(
        "Site Intelligence",
        "How the three sites compare, when THI peaks during the day, and the weather behind it.",
    )

    try:
        raw = data.historical()
        sites = data.sites()
    except data.DataUnavailable as exc:
        components.database_error(str(exc))
        return

    if raw.empty:
        st.info("No valid historical readings are stored in the database yet.")
        return

    readings = analysis.prepare_history(raw)
    first_day, last_day = readings["date"].min(), readings["date"].max()
    chosen = st.date_input(
        "Period (Saudi Arabia date)",
        value=(first_day, last_day),
        min_value=first_day,
        max_value=last_day,
        key="sites_period",
    )
    if not isinstance(chosen, (tuple, list)) or len(chosen) != 2:
        st.info("Select a start and an end date.")
        return

    period = analysis.filter_dates(readings, chosen[0], chosen[1])
    if period.empty:
        st.info("No readings in this period.")
        return

    present = analysis.ordered_sites(period)
    selected = st.selectbox("Site for the detail views", present, key="site_detail")
    site_rows = period[period["site"] == selected]

    components.section("Requested sites", "Representative points used for the weather requests (GeoNames).")
    components.show_chart(charts.site_map(sites, selected))
    components.note(
        "Each point is the requested location. The weather values come from the model grid cell nearest to it; "
        "the grid-cell centre is stored with every row (grid_cell_latitude and grid_cell_longitude)."
    )

    components.section(
        "Site-to-site comparison",
        "Peak THI, its timing and the context variables for the selected period.",
    )
    peaks = analysis.site_peaks(period)
    if peaks.empty:
        st.info("No THI values are stored for this period.")
    else:
        st.dataframe(_comparison_table(period, peaks), width="stretch", hide_index=True)

    shared = analysis.identical_series_pairs(period)
    if shared:
        pairs = "; ".join(f"{a} and {b}" for a, b in shared)
        components.note(
            f"Identical hourly values: {pairs}. These sites fall in the same model grid cell, so the "
            "model cannot tell them apart."
        )

    components.section(
        "THI by hour of day",
        "Mean THI for each hour of the day across the period. Use it to see when heat stress usually peaks.",
    )
    profile = analysis.hour_profile(period)
    components.show_chart(charts.hour_profile(profile, "Mean THI by hour of day, all sites"))
    peak_hour = analysis.peak_hour_of_day(profile)
    if peak_hour is not None:
        hour, value, count = peak_hour
        scope = "the three sites" if count == 3 else f"the {count} sites shown"
        components.note(
            f"Across {scope}, the highest average THI falls around {hour:02d}:00 Saudi time "
            f"({value:.2f} °C)."
        )

    components.section(
        f"THI by date and hour: {selected}",
        "Each cell is the mean THI for one hour on one date. Empty cells have no stored reading.",
    )
    matrix = analysis.thi_heatmap(site_rows)
    if matrix.dropna(how="all").empty:
        st.info("No THI values for this site in the period.")
    else:
        components.show_chart(charts.thi_heatmap(matrix, selected))

    components.section(
        f"Temperature and humidity context: {selected}",
        "Hourly values behind the THI, in Saudi time.",
    )
    context = analysis.temperature_humidity_range(site_rows)
    if context["temperature_min"] is not None:
        components.note(
            f"Temperature ranges from {context['temperature_min']:.1f} °C to {context['temperature_max']:.1f} °C; "
            f"relative humidity from {context['humidity_min']:.0f} % to {context['humidity_max']:.0f} %."
        )
    components.show_chart(charts.temperature_humidity(site_rows, selected))

    with st.expander("Optional analytical threshold (user-set, not a safety standard)"):
        st.markdown(
            f'<div style="color:{MUTED_TEXT};font-size:0.9rem">Enter any THI value to count the hours at or '
            "above it. This is an exploratory, user-configurable analytical threshold. It is not a validated "
            "medical, occupational or public-health warning level, and no such level is adopted by this project."
            "</div>",
            unsafe_allow_html=True,
        )
        if peaks.empty:
            st.info("No THI values are stored for this period.")
        else:
            default = round(float(period["thi_value"].mean()), 1)
            threshold = st.number_input(
                "Analytical threshold (THI, °C)",
                min_value=-20.0, max_value=60.0, value=default, step=0.5, key="analytical_threshold",
            )
            table = analysis.threshold_hours(period, threshold)
            components.show_chart(charts.threshold_bars(table, threshold))

    components.section("Caveats")
    components.panel([
        "Values are modelled for grid cells. They are not station measurements.",
        "THI here is the Temperature-Humidity Index. It is not the Wet Bulb Globe Temperature (WBGT).",
        "The data project stores the grid-cell centre and its distance rule in the data contract; "
        "neighbouring sites can share one grid cell.",
    ])
