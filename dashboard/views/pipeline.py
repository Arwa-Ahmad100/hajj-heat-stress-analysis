"""Page 4: Data Pipeline & Quality. Stages of the pipeline and the counts that are actually stored."""

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from dashboard import components, data
from src.config import DISPLAY_TIMEZONE


def _riyadh(value) -> str:
    if value is None or pd.isna(value):
        return "Not available"
    return f"{pd.Timestamp(value).tz_convert(DISPLAY_TIMEZONE):%d %b %Y %H:%M}"


def _sources_table(sources: pd.DataFrame) -> pd.DataFrame:
    table = pd.DataFrame({
        "Source": sources["source_name"],
        "Model": sources["model"],
        "Data type": sources["data_type"],
        "Readings": sources["readings"].astype(int),
        "Invalid readings": sources["invalid_readings"].astype(int),
        "Missing measurement (%)": (
            sources["missing_measurements"].astype(float) / sources["readings"].astype(float) * 100
        ).round(2),
        "First timestamp (Saudi time)": sources["first_timestamp_utc"].map(_riyadh),
        "Last timestamp (Saudi time)": sources["last_timestamp_utc"].map(_riyadh),
        "Last collection (Saudi time)": sources["last_retrieved_at_utc"].map(_riyadh),
    })
    return table


def _forecast_table(summary: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "Site": summary["location_name"],
        "Stored rows": summary["stored_rows"].astype(int),
        "Valid hours": summary["valid_hours"].astype(int),
        "Highest revision": summary["highest_revision"].astype(int),
        "Rows revised after first observation": summary["value_changed_rows"].astype(int),
        "Last collection (Saudi time)": summary["last_collected_at_utc"].map(_riyadh),
    })


def render() -> None:
    components.page_header(
        "Data Pipeline & Quality",
        "How the data moves from the APIs to this dashboard, and what the database records about each step.",
    )

    try:
        snapshot = data.pipeline()
    except data.DataUnavailable as exc:
        components.database_error(str(exc))
        return

    sources = snapshot["sources"]
    coverage = snapshot["thi_coverage"]
    counts = snapshot["table_counts"].set_index("table_name")["row_count"].astype(int)
    total_readings = int(sources["readings"].astype(int).sum()) if not sources.empty else 0
    invalid_total = int(sources["invalid_readings"].astype(int).sum()) if not sources.empty else 0
    missing_total = int(sources["missing_measurements"].astype(int).sum()) if not sources.empty else 0
    valid_readings = int(coverage.iloc[0]["valid_readings"]) if not coverage.empty else 0
    with_thi = int(coverage.iloc[0]["readings_with_thi"]) if not coverage.empty else 0
    source_names = ", ".join(sorted({f"{row.source_name} ({row.model})" for row in sources.itertuples()})) or "none stored"

    components.section(
        "Pipeline",
        "Each box describes a stage with the counts the database holds for it. Stages without stored counts say so.",
    )
    components.flow([
        ("External APIs", source_names),
        ("Raw storage", "Not available: this page does not count raw files. Forecast rows keep a raw_file reference."),
        ("Data cleaning", f"Missing measurement in {missing_total:,} of {total_readings:,} stored readings."),
        ("Validation", f"{invalid_total:,} readings flagged invalid and kept, not deleted."),
        ("PostgreSQL", f"{counts.get('weather_readings', 0):,} weather readings, "
                       f"{counts.get('forecast_revisions', 0):,} forecast revisions."),
        ("THI processing", f"THI stored for {with_thi:,} of {valid_readings:,} valid historical readings."),
        ("Analytics dashboard", "Read-only queries against this database."),
    ])

    components.section("Sources and coverage", "Counts and time ranges stored for each source and model.")
    if sources.empty:
        st.info("No weather readings are stored yet.")
    else:
        st.dataframe(_sources_table(sources), width="stretch", hide_index=True)

    components.section("Quality checks")
    duplicates = snapshot["duplicate_rows"]
    left, middle, right = st.columns(3)
    with left:
        components.stat_card(
            "Duplicate readings",
            f"{duplicates:,}",
            "Same location, source and hour. The table's unique constraint prevents them.",
        )
    with middle:
        components.stat_card(
            "Invalid readings",
            f"{invalid_total:,}",
            "Kept in the table with is_valid = FALSE, and excluded from the charts.",
            accent="orange",
        )
    with right:
        components.stat_card(
            "Readings with a missing measurement",
            f"{missing_total:,}",
            "Temperature or relative humidity is empty.",
        )

    components.section(
        "Forecast revision tracking",
        "Forecast revisions are stored each time a collection changes a value. Rows are never overwritten.",
    )
    summary = snapshot["forecast_summary"]
    if summary.empty:
        components.not_available("Forecast revisions", "No forecast revisions are stored yet.")
    else:
        st.dataframe(_forecast_table(summary), width="stretch", hide_index=True)

    components.section("Scheduler and ingestion status")
    run = data.last_scheduler_run()
    left, right = st.columns(2)
    with left:
        if run is None:
            components.not_available(
                "Last scheduler run",
                "The local scheduler run log is not on this machine (data/state/scheduler_runs.jsonl).",
            )
        else:
            steps = run.get("steps", {})
            step_text = ", ".join(f"{name}: {info.get('status', 'unknown')}" for name, info in steps.items())
            components.stat_card(
                "Last scheduler run",
                "Completed without failed steps" if run.get("ok") else "At least one step failed",
                f"Started {_riyadh(run.get('started_at_utc'))}. {step_text}",
            )
    with right:
        components.not_available(
            "Ingestion run status",
            "The pipeline does not write the ingestion_runs table yet. A future step should record each run there.",
        )

    components.section("Table row counts")
    st.dataframe(
        pd.DataFrame({"Table": counts.index, "Rows": counts.values}),
        width="stretch", hide_index=True,
    )

    components.note(
        f"Checked against the database at {datetime.now(timezone.utc):%d %b %Y %H:%M} UTC."
    )
