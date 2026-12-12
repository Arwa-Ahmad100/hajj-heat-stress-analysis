"""Page 3: Forecast Intelligence. Stored ECMWF IFS revisions, their coverage and the THI they imply."""

import pandas as pd
import streamlit as st

from dashboard import analysis, charts, components, data


def _coverage_table(summary: pd.DataFrame) -> pd.DataFrame:
    table = analysis.forecast_site_coverage(summary)
    out = pd.DataFrame({
        "Site": table["site"],
        "Stored valid hours": table["valid_hours"].astype(int),
        "First valid hour (Saudi time)": table["first_valid_riyadh"].map(lambda t: f"{t:%d %b %Y %H:%M}"),
        "Last valid hour (Saudi time)": table["last_valid_riyadh"].map(lambda t: f"{t:%d %b %Y %H:%M}"),
        "Span from first to last hour (hours)": table["span_hours"],
        "Continuous hours": table["continuous"].map({True: "yes", False: "no"}),
        "Highest revision stored": table["highest_revision"].astype(int),
        "Last collection (Saudi time)": table["last_collected_riyadh"].map(lambda t: f"{t:%d %b %Y %H:%M}"),
    })
    return out


def render() -> None:
    components.page_header(
        "Forecast Intelligence",
        "Stored ECMWF IFS forecasts for the three sites: how far they reach, how they were revised, and the THI they imply.",
    )

    try:
        raw = data.forecast()
        snapshot = data.pipeline()
    except data.DataUnavailable as exc:
        components.database_error(str(exc))
        return

    components.panel([
        "These are forecast values stored at collection time. They are not real-time measurements.",
        "The model run time is not reported by the Open-Meteo Forecast API, so it is not shown.",
        "Historical values (ERA5-Land) are shown on the other pages. The two are never combined here.",
        "A break in a line means no valid forecast value is stored for those hours. The line is not joined across it.",
        "A stored hour that is already past is an earlier forecast value, not a current prediction.",
    ])

    if raw.empty:
        st.info("No forecast revisions are stored in the database yet.")
        return

    readings = analysis.prepare_forecast(raw)

    components.section(
        "Stored forecast coverage",
        "What the database holds for each site. The span is the range actually stored, not a promised horizon.",
    )
    summary = snapshot["forecast_summary"]
    if summary.empty:
        st.info("No forecast revision summary is available.")
    else:
        st.dataframe(_coverage_table(summary), width="stretch", hide_index=True)

    components.section(
        "Forecast THI for the stored hours",
        "Latest revision for each valid hour. Each line is one site, in Saudi time. Breaks mark missing hours.",
    )
    components.show_chart(charts.forecast_trajectory(readings, "Forecast THI by site, ECMWF IFS latest revision"))

    peaks = analysis.site_peaks(readings)
    components.section("Peak forecast THI by site")
    if peaks.empty:
        st.info("No forecast THI values are stored.")
    else:
        left, right = st.columns([3, 2])
        with left:
            components.show_chart(charts.peak_bars(peaks, "Highest forecast THI per site, stored hours"))
        with right:
            display = peaks.copy()
            display["peak_time"] = display["peak_time"].map(lambda t: f"{t:%d %b %Y %H:%M}")
            st.dataframe(
                display.rename(columns={
                    "site": "Site", "peak_thi": "Peak THI (°C)", "peak_time": "Peak valid hour (Saudi time)",
                    "mean_thi": "Mean THI (°C)", "hours_with_thi": "Hours with THI",
                }).round(2),
                width="stretch", hide_index=True,
            )

    components.section("Highest forecast hours", "The ten hours with the highest forecast THI, across sites.")
    top = analysis.top_forecast_hours(readings, 10)
    if top.empty:
        st.info("No forecast THI values are stored.")
    else:
        top["time"] = top["time"].map(lambda t: f"{t:%d %b %Y %H:%M}")
        st.dataframe(
            top.rename(columns={
                "site": "Site", "time": "Valid hour (Saudi time)", "thi_value": "THI (°C)",
                "temperature_c": "Temperature (°C)", "relative_humidity_pct": "Relative humidity (%)",
                "revision": "Revision",
            }).round(2),
            width="stretch", hide_index=True,
        )
