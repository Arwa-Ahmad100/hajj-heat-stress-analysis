
"""Hajj Heat Stress Analysis: dashboard entry point.

Run from the project root:
    python -m streamlit run dashboard/app.py

PostgreSQL is read through DATABASE_URL
(src/database/connection.py), with read-only sessions.
The dashboard never writes to the database and never recalculates THI.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from dashboard import theme
from dashboard.views import executive, explorer, forecast, pipeline, site_intelligence

st.set_page_config(
    page_title="Hajj Heat Stress Analysis",
    layout="wide"
)

theme.apply_theme(st)


def refresh_data():
    st.cache_data.clear()
    st.session_state["last_refresh"] = datetime.now(
        ZoneInfo("Asia/Riyadh")
    ).strftime("%H:%M:%S")


if "last_refresh" not in st.session_state:
    st.session_state["last_refresh"] = datetime.now(
        ZoneInfo("Asia/Riyadh")
    ).strftime("%H:%M:%S")


with st.sidebar:
    st.markdown("**Hajj Heat Stress Analysis**")
    st.caption(
        "Data Engineering course project. "
        "Mina, Muzdalifah and Arafat."
    )

    if st.button(
        "Refresh data",
        help="Clear cached database results and read them again."
    ):
        refresh_data()
        st.rerun()

    st.divider()

    auto_refresh = st.toggle(
        "Auto Refresh",
        value=False
    )

    refresh_interval = st.selectbox(
        "Refresh interval (seconds)",
        options=[15, 30, 60, 120, 300],
        index=2,
        disabled=not auto_refresh
    )

    @st.fragment(
        run_every=refresh_interval if auto_refresh else None
    )
    def refresh_monitor():
        if auto_refresh:
            now = datetime.now(ZoneInfo("Asia/Riyadh"))
            previous = st.session_state.get("refresh_timer")

            if previous is None:
                st.session_state["refresh_timer"] = now
            elif (now - previous).total_seconds() >= refresh_interval:
                st.session_state["refresh_timer"] = now
                refresh_data()
                st.rerun(scope="app")
        else:
            st.session_state.pop("refresh_timer", None)

        st.caption(
            f"Last refresh: {st.session_state['last_refresh']} "
            "(Saudi time)"
        )

    refresh_monitor()


navigation = st.navigation([
    st.Page(
        executive.render,
        title="Executive Overview",
        url_path="overview",
        default=True
    ),
    st.Page(
        site_intelligence.render,
        title="Site Intelligence",
        url_path="sites"
    ),
    st.Page(
        forecast.render,
        title="Forecast Intelligence",
        url_path="forecast"
    ),
    st.Page(
        pipeline.render,
        title="Data Pipeline & Quality",
        url_path="pipeline"
    ),
    st.Page(
        explorer.render,
        title="Data Explorer",
        url_path="explorer"
    ),
])

navigation.run()
