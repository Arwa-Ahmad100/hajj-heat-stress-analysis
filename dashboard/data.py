"""Cached, read-only access to PostgreSQL and to the scheduler run log, for the dashboard pages.

Only this module opens database connections. Each connection is read-only, and it is closed after one call.
Failures raise DataUnavailable, which carries the error type name only: never the URL or the password.
"""

import json
from pathlib import Path
from typing import Any, Dict, Optional

import streamlit as st

from dashboard import queries

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEDULER_LOG = PROJECT_ROOT / "data" / "state" / "scheduler_runs.jsonl"
CACHE_SECONDS = 300


class DataUnavailable(Exception):
    """PostgreSQL could not be read. str(exc) is the error type name only."""


def _read(loader):
    try:
        from src.database.connection import connect

        with connect() as conn:
            conn.read_only = True
            return loader(conn)
    except Exception as exc:  # connection, configuration or query errors
        raise DataUnavailable(type(exc).__name__) from exc


def _pipeline_snapshot(conn) -> Dict[str, Any]:
    return {
        "sources": queries.get_source_summary(conn),
        "duplicate_rows": queries.get_duplicate_rows(conn),
        "thi_coverage": queries.get_thi_coverage(conn),
        "table_counts": queries.get_table_counts(conn),
        "forecast_summary": queries.get_forecast_revisions_summary(conn),
    }


@st.cache_data(ttl=CACHE_SECONDS, show_spinner="Reading stored historical readings…")
def historical():
    return _read(queries.get_all_historical_weather)


@st.cache_data(ttl=CACHE_SECONDS, show_spinner="Reading stored forecast revisions…")
def forecast():
    return _read(queries.get_all_latest_forecast)


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def sites():
    return _read(queries.get_sites)


@st.cache_data(ttl=CACHE_SECONDS, show_spinner="Reading pipeline metadata…")
def pipeline():
    return _read(_pipeline_snapshot)


def last_scheduler_run() -> Optional[Dict[str, Any]]:
    """The newest line of the local scheduler run log, or None when the log is not on this machine."""
    if not SCHEDULER_LOG.exists():
        return None
    last = None
    with open(SCHEDULER_LOG, "r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                last = line
    if last is None:
        return None
    try:
        return json.loads(last)
    except json.JSONDecodeError:
        return None
