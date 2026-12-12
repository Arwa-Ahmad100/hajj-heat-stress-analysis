"""Hajj Heat Stress Analysis: dashboard entry point.

Run from the project root:
    python -m streamlit run dashboard/app.py

PostgreSQL is read through DATABASE_URL (src/database/connection.py), with read-only sessions.
The dashboard never writes to the database and never recalculates THI.
"""

import streamlit as st

from dashboard import theme
from dashboard.views import executive, explorer, forecast, pipeline, site_intelligence

st.set_page_config(page_title="Hajj Heat Stress Analysis", layout="wide")
theme.apply_theme(st)

with st.sidebar:
    st.markdown("**Hajj Heat Stress Analysis**")
    st.caption("Data Engineering course project. Mina, Muzdalifah and Arafat.")
    if st.button("Refresh data", help="Clear cached database results and read them again."):
        st.cache_data.clear()
        st.rerun()

navigation = st.navigation([
    st.Page(executive.render, title="Executive Overview", url_path="overview", default=True),
    st.Page(site_intelligence.render, title="Site Intelligence", url_path="sites"),
    st.Page(forecast.render, title="Forecast Intelligence", url_path="forecast"),
    st.Page(pipeline.render, title="Data Pipeline & Quality", url_path="pipeline"),
    st.Page(explorer.render, title="Data Explorer", url_path="explorer"),
])
navigation.run()
