"""Page 1: Executive Overview. Stored historical THI for the three sites, by period or by Hajj season."""

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from dashboard import analysis, charts, components, data
from dashboard.theme import DARK_TEXT
from src.config import DISPLAY_TIMEZONE
from src.ingestion.hajj_seasons import SEASONS

FULL_PERIOD = "Full stored period"


def _freshness_detail(hours) -> str:
    if hours is None:
        return "No collection time is stored."
    if hours < 1:
        return "Collected less than an hour ago (retrieval time stored in the database)."
    return f"Collected about {hours:.0f} hours before this page was loaded."


def _season_label(season) -> str:
    return f"{season.key} AH / {season.local_start.year}"


def _season_choice(readings: pd.DataFrame):
    """Return (label, season or None). The selector lists every documented season."""
    labels = {_season_label(season): season for season in SEASONS.values()}
    choice = st.selectbox(
        "Hajj season",
        [FULL_PERIOD, *labels],
        key="executive_season",
        help="A season covers 8 to 13 Dhu al-Hijjah in Saudi Arabia time. Seasons without stored readings show no data.",
    )
    return choice, labels.get(choice)


def _season_comparison(readings: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for season in SEASONS.values():
        window = analysis.filter_dates(readings, season.local_start, season.local_end)
        row = {
            "Season": _season_label(season),
            "Window (Saudi time)": f"{season.local_start:%d %b} to {season.local_end:%d %b %Y}",
            "Stored hourly readings": int(window["thi_value"].notna().sum()),
        }
        peaks = analysis.site_peaks(window) if not window.empty else pd.DataFrame()
        by_site = {site: peak for site, peak in zip(peaks.get("site", []), peaks.get("peak_thi", []))}
        for site in analysis.SITE_ORDER:
            row[f"{site} peak THI (°C)"] = round(float(by_site[site]), 2) if site in by_site else None
        rows.append(row)
    return pd.DataFrame(rows)


def render() -> None:
    components.page_header(
        "Heat Stress Analysis at Hajj Sites",
        "Modelled Temperature-Humidity Index (THI) at Mina, Muzdalifah and Arafat, from the stored "
        "historical readings of this project's data pipeline.",
    )

    try:
        raw = data.historical()
    except data.DataUnavailable as exc:
        components.database_error(str(exc))
        return

    if raw.empty:
        st.info("No valid historical readings are stored in the database yet.")
        return

    readings = analysis.prepare_history(raw)
    first_day, last_day = readings["date"].min(), readings["date"].max()

    st.caption(
        "Dataset: historical ERA5-Land values from Open-Meteo, one row per site and hour. "
        "These are modelled grid-cell values, not station measurements or real-time observations."
    )

    choice, season = _season_choice(readings)
    if season is None:
        chosen = st.date_input(
            "Period (Saudi Arabia date)",
            value=(first_day, last_day),
            min_value=first_day,
            max_value=last_day,
            key="executive_period",
        )
        if not isinstance(chosen, (tuple, list)) or len(chosen) != 2:
            st.info("Select a start and an end date.")
            return
        start_day, end_day = min(chosen), max(chosen)
    else:
        start_day, end_day = season.local_start, season.local_end
        st.caption(
            f"Season window: {season.local_start:%d %b %Y} to {season.local_end:%d %b %Y} (Saudi time), "
            f"day of Arafah {season.day_of_arafah:%d %b %Y}. Window and source are in "
            "src/ingestion/hajj_seasons.py."
        )

    period = analysis.filter_dates(readings, start_day, end_day)
    peaks = analysis.site_peaks(period)
    profile = analysis.hour_profile(period)
    tied = analysis.top_sites(peaks)

    components.section("Highest peak in the period")
    left, middle, right = st.columns(3)
    with left:
        if not tied:
            components.stat_card("Highest THI site", "Not available", "No THI values in this period.")
        elif len(tied) > 1:
            components.stat_card("Highest THI site", " and ".join(tied), "Equal peak THI, to 3 decimals.")
        else:
            components.stat_card("Highest THI site", tied[0], "Site with the highest peak THI.")
    with middle:
        if peaks.empty:
            components.stat_card("Maximum THI", "Not available", "No THI values in this period.")
        else:
            top = peaks.iloc[0]
            components.stat_card(
                "Maximum THI",
                f"{top['peak_thi']:.2f} °C",
                f"{top['site']}, {top['peak_time']:%d %b %Y %H:%M} (Saudi time)",
            )
    with right:
        coverage = analysis.history_coverage(period)
        components.stat_card(
            "Readings with THI",
            f"{coverage['with_thi']:,}",
            f"of {coverage['readings']:,} valid hourly readings in the period",
            accent="orange",
        )

    components.section(
        "THI through the period",
        "Each line is one site. Values are hourly THI from the stored historical readings, in Saudi time. "
        "A break in a line means no stored value for those hours.",
    )
    if period.empty or period["thi_value"].isna().all():
        st.info("No THI values are stored for this period.")
    else:
        components.show_chart(charts.thi_trend(period, "Hourly THI by site, historical ERA5-Land"))

    span_days = (end_day - start_day).days + 1
    if span_days >= 2 and tied and not period.empty:
        top_site = tied[0]
        components.section(
            "Hourly THI heatmap",
            f"Mean THI by date and hour of day for {top_site}, the site with the highest peak in this period.",
        )
        matrix = analysis.thi_heatmap(period[period["site"] == top_site])
        if matrix.empty:
            st.info("No THI values are stored for this site in the period.")
        else:
            components.show_chart(charts.thi_heatmap(matrix, top_site))

    components.section(
        "Seasonal comparison",
        "Peak THI per site in each documented Hajj season window. A season with no stored readings shows no value.",
    )
    st.dataframe(_season_comparison(readings), width="stretch", hide_index=True)

    components.section("What the data shows")
    components.panel(analysis.insight_lines(peaks, profile))

    components.section("Data freshness")
    now = datetime.now(timezone.utc)
    last_collected = raw["retrieved_at_utc"].max()
    hours = analysis.hours_since(pd.Timestamp(last_collected), now) if pd.notna(last_collected) else None
    left, right = st.columns(2)
    with left:
        stored_last = pd.Timestamp(last_collected).tz_convert(DISPLAY_TIMEZONE) if hours is not None else None
        components.stat_card(
            "Last historical collection (retrieval time)",
            f"{stored_last:%d %b %Y %H:%M}" if stored_last is not None else "Not available",
            _freshness_detail(hours),
        )
    with right:
        components.stat_card(
            "Latest observation hour in the dataset",
            f"{readings['time'].max():%d %b %Y %H:%M}",
            "The hour the value describes (Saudi time), not the time it was collected.",
            accent="orange",
        )

    st.markdown(
        f'<div style="color:{DARK_TEXT};font-size:1rem;margin-top:1.25rem">'
        "THI is computed from modelled values and is not WBGT. No health-risk category is applied on this "
        "page. See Site Intelligence for the grid-cell caveats.</div>",
        unsafe_allow_html=True,
    )
