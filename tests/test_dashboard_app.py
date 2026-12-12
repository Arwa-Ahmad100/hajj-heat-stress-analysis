"""Page-level tests: every dashboard page renders with synthetic data, and fails gracefully without PostgreSQL.

These run Streamlit's AppTest in-process. No database, network or browser is used.
"""

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from dashboard import data

APP = Path(__file__).resolve().parent.parent / "dashboard" / "app.py"
START = datetime(2025, 6, 4, 21, tzinfo=timezone.utc)  # 5 June 00:00 Saudi time
SITES = [("mina", "Mina"), ("muzdalifah", "Muzdalifah"), ("arafat", "Arafat")]


def historical_frame(hours=48):
    rows = []
    for index, (key, name) in enumerate(SITES):
        for hour in range(hours):
            temperature = 34.0 + index + 4.0 * math.sin(hour / 24 * 2 * math.pi)
            humidity = 35.0 + 10.0 * math.cos(hour / 24 * 2 * math.pi)
            thi = temperature - 0.55 * (1 - 0.01 * humidity) * (temperature - 14.5)  # fixture only
            rows.append({
                "location_key": key, "location_name": name,
                "timestamp_utc": START + timedelta(hours=hour),
                "temperature_c": round(temperature, 2), "relative_humidity_pct": round(humidity, 2),
                "thi_value": round(thi, 3),
                "retrieved_at_utc": datetime(2026, 12, 10, 6, tzinfo=timezone.utc),
            })
    return pd.DataFrame(rows)


def forecast_frame(hours=72):
    rows = []
    for index, (key, name) in enumerate(SITES):
        for hour in range(hours):
            temperature = 33.0 + index + hour % 6
            humidity = 30.0 + hour % 10
            thi = temperature - 0.55 * (1 - 0.01 * humidity) * (temperature - 14.5)  # fixture only
            rows.append({
                "location_key": key, "location_name": name,
                "valid_time_utc": START + timedelta(hours=hour), "revision": 2,
                "temperature_c": temperature, "relative_humidity_pct": humidity,
                "thi_value": round(thi, 3),
                "forecast_retrieved_at_utc": datetime(2026, 12, 9, 12, tzinfo=timezone.utc),
            })
    return pd.DataFrame(rows)


def forecast_summary_frame():
    rows = []
    for key, name in SITES:
        rows.append({
            "location_key": key, "location_name": name, "stored_rows": 144, "valid_hours": 72,
            "first_valid_time_utc": START, "last_valid_time_utc": START + timedelta(hours=71),
            "highest_revision": 2, "value_changed_rows": 0,
            "last_collected_at_utc": datetime(2026, 12, 9, 12, tzinfo=timezone.utc),
        })
    return pd.DataFrame(rows)


def pipeline_snapshot():
    return {
        "sources": pd.DataFrame([
            {"source_name": "open-meteo-historical", "model": "era5_land", "data_type": "historical",
             "readings": 144, "invalid_readings": 0, "missing_measurements": 0,
             "first_timestamp_utc": START, "last_timestamp_utc": START + timedelta(hours=47),
             "last_retrieved_at_utc": datetime(2026, 12, 10, 6, tzinfo=timezone.utc)},
        ]),
        "duplicate_rows": 0,
        "thi_coverage": pd.DataFrame([{"valid_readings": 144, "readings_with_thi": 144}]),
        "table_counts": pd.DataFrame([
            {"table_name": "weather_readings", "row_count": 144},
            {"table_name": "forecast_revisions", "row_count": 216},
            {"table_name": "heat_stress_results", "row_count": 144},
            {"table_name": "hajj_statistics", "row_count": 0},
        ]),
        "forecast_summary": forecast_summary_frame(),
    }


@pytest.fixture
def synthetic_database(monkeypatch):
    st.cache_data.clear()
    site_frame = pd.DataFrame([
        {"location_key": key, "location_name": name, "latitude": 21.37 + i * 0.01, "longitude": 39.9}
        for i, (key, name) in enumerate(SITES)
    ])
    monkeypatch.setattr(data, "historical", lambda: historical_frame())
    monkeypatch.setattr(data, "forecast", lambda: forecast_frame())
    monkeypatch.setattr(data, "sites", lambda: site_frame)
    monkeypatch.setattr(data, "pipeline", pipeline_snapshot)
    monkeypatch.setattr(data, "last_scheduler_run", lambda: None)
    yield
    st.cache_data.clear()


def run_app(script):
    at = AppTest.from_string(script, default_timeout=60)
    at.run()
    return at


PAGES = ["executive", "site_intelligence", "forecast", "pipeline", "explorer"]


@pytest.mark.parametrize("page", PAGES)
def test_each_page_renders_with_synthetic_data(synthetic_database, page):
    at = run_app(f"from dashboard.views import {page}\n{page}.render()\n")
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


def test_executive_page_names_the_highest_site_and_shows_the_stored_freshness(synthetic_database):
    at = run_app("from dashboard.views import executive\nexecutive.render()\n")
    assert not at.exception
    text = " ".join(md.value for md in at.markdown)
    assert "Highest THI site" in text
    assert "Last historical collection" in text
    assert "not WBGT" in text or "not WBGT" in " ".join(m.value for m in at.markdown)


def test_forecast_page_states_stored_coverage_without_a_72_hour_claim(synthetic_database):
    at = run_app("from dashboard.views import forecast\nforecast.render()\n")
    assert not at.exception
    text = " ".join(md.value for md in list(at.markdown) + list(at.caption))
    assert "not real-time measurements" in text
    assert "not a promised horizon" in text
    assert "72-hour" not in text and "72 hour" not in text.lower()


def test_pipeline_page_labels_unstored_metadata_as_not_available(synthetic_database):
    at = run_app("from dashboard.views import pipeline\npipeline.render()\n")
    assert not at.exception
    text = " ".join(md.value for md in at.markdown)
    assert "Ingestion run status" in text and "Not available" in text
    assert "Last scheduler run" in text


def test_database_failure_shows_an_error_and_never_the_url(monkeypatch):
    st.cache_data.clear()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    at = run_app("from dashboard.views import executive\nexecutive.render()\n")
    assert not at.exception
    assert at.error, "the page should explain that PostgreSQL could not be read"
    message = at.error[0].value
    assert "PostgreSQL could not be read" in message
    assert "DatabaseConfigError" in message
    assert "postgresql://" not in message


def test_data_unavailable_never_carries_the_url():
    error = data.DataUnavailable("OperationalError")
    assert str(error) == "OperationalError"


def test_scheduler_log_reader_returns_the_last_record(tmp_path, monkeypatch):
    log = tmp_path / "scheduler_runs.jsonl"
    log.write_text(
        json.dumps({"started_at_utc": "2026-12-10T06:00:00+00:00", "ok": True, "steps": {}}) + "\n"
        + json.dumps({"started_at_utc": "2026-12-10T07:00:00+00:00", "ok": False, "steps": {}}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(data, "SCHEDULER_LOG", log)
    assert data.last_scheduler_run()["started_at_utc"] == "2026-12-10T07:00:00+00:00"


def test_scheduler_log_reader_is_none_when_missing_or_corrupt(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "SCHEDULER_LOG", tmp_path / "missing.jsonl")
    assert data.last_scheduler_run() is None
    corrupt = tmp_path / "corrupt.jsonl"
    corrupt.write_text("not json\n", encoding="utf-8")
    monkeypatch.setattr(data, "SCHEDULER_LOG", corrupt)
    assert data.last_scheduler_run() is None
