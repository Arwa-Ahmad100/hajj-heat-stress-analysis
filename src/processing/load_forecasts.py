"""Load forecast revisions from the local revision store into PostgreSQL (Member 3).

Status: WRITTEN, tested by tests/test_load_forecasts.py (offline, fake connection) and checked
against PostgreSQL with sql/hajj_schema.sql. Agreed with Member 2: Member 3 writes this loader;
the table forecast_revisions and its natural key come from sql/hajj_schema.sql (Member 2).

Input:  data/state/forecast_revisions.jsonl, written by src.ingestion.forecast_revisions
        (Member 1). One line per NEW or CHANGED forecast value; a line never changes after it is
        written (docs/forecast_collection.md section 7).
Output: rows in forecast_revisions.

Rules (docs/forecast_collection.md section 7, docs/data_contract.md section 8):
    - Natural key: (location_id, source_id, valid_time_utc, revision), UNIQUE in the schema.
    - INSERT ... ON CONFLICT DO NOTHING: loading the same file twice is a no-op, because a
      revision line is never edited. Existing rows are never updated or deleted.
    - location_key -> locations.location_id; (source, model, 'forecast') -> weather_sources.
    - valid_time_utc and first_seen_at_utc are UTC. model_run_time_utc stays NULL (the API does
      not report it; the schema enforces NULL).
    - Only forecast lines are accepted. A line with data_type other than 'forecast', an unknown
      site, or a missing key field stops the load with an error and nothing is written (one
      transaction), so the database never holds half a file.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.ingestion.forecast_revisions import RevisionStore, value_fingerprint

DEFAULT_STATE_DIR = Path("data/state")
REQUIRED = ("location_key", "source", "model", "valid_time_utc", "revision", "change_type")
CHANGE_TYPES = ("first_observation", "value_changed")  # data_contract.md section 8; CHECK in sql/hajj_schema.sql

INSERT_REVISION_SQL = """
INSERT INTO forecast_revisions (
    location_id, source_id, valid_time_utc, revision, change_type, changed_fields,
    temperature_c, relative_humidity_pct, value_fingerprint, previous_value_fingerprint,
    first_seen_at_utc, first_seen_run_id, raw_file, model_run_time_utc
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL)
ON CONFLICT (location_id, source_id, valid_time_utc, revision) DO NOTHING
RETURNING forecast_revision_id
"""

SELECT_LOCATIONS_SQL = "SELECT location_key, location_id FROM locations"
ENSURE_SOURCE_SQL = (
    "INSERT INTO weather_sources (source_name, model, data_type) VALUES (%s, %s, 'forecast') "
    "ON CONFLICT (source_name, model, data_type) DO NOTHING"
)
SELECT_SOURCE_SQL = (
    "SELECT source_id FROM weather_sources WHERE source_name = %s AND model = %s AND data_type = 'forecast'"
)


class ForecastLoadError(ValueError):
    """A revision line cannot be stored; nothing from this load was written."""


@dataclass(frozen=True)
class ForecastLoadResult:
    lines: int = 0
    inserted: int = 0
    already_present: int = 0


def _utc(value: Any, field: str, line: int) -> datetime:
    try:
        moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise ForecastLoadError(f"line {line}: {field} is not an ISO 8601 time: {value!r}") from None
    if moment.tzinfo is None:
        raise ForecastLoadError(f"line {line}: {field} has no time zone: {value!r}")
    return moment


def _legacy_initial_observation_problem(row: Dict[str, Any]) -> Optional[str]:
    """Why a line without change_type cannot be read as a first observation (None if it can).

    Legacy lines were written before change_type and changed_fields existed (docs/forecast_collection.md,
    section 7). They are first observations only when every provenance field agrees with that reading.
    """
    revision = row.get("revision")
    if not (isinstance(revision, int) and not isinstance(revision, bool) and revision == 1):
        return f"revision is {revision!r}, not 1"
    if row.get("previous_value_fingerprint") is not None:
        return "previous_value_fingerprint is set"
    for field in ("temperature_c", "relative_humidity_pct", "value_fingerprint", "first_seen_at_utc", "first_seen_run_id"):
        if row.get(field) in (None, ""):
            return f"{field} is missing"
    if row.get("model_run_time_utc") is not None:
        return "model_run_time_utc is set"
    if row.get("changed_fields") not in (None, []):
        return "changed_fields is not empty"
    if value_fingerprint(row["temperature_c"], row["relative_humidity_pct"]) != row["value_fingerprint"]:
        return "value_fingerprint does not match temperature_c and relative_humidity_pct"
    return None


def normalize_legacy(row: Dict[str, Any], line: int) -> Dict[str, Any]:
    """Return the line as it should be stored. Lines with change_type are returned unchanged.

    A legacy line without change_type becomes first_observation with changed_fields [] (the documented
    value for a first observation) only when it is a consistent initial observation. Any other line
    without change_type is refused. The input dict is never modified, and the JSONL file is never rewritten.
    """
    if row.get("change_type") not in (None, ""):
        return row
    problem = _legacy_initial_observation_problem(row)
    if problem is not None:
        raise ForecastLoadError(
            f"line {line}: no change_type and not a consistent legacy first observation: {problem}")
    _utc(row["first_seen_at_utc"], "first_seen_at_utc", line)
    return {**row, "change_type": "first_observation", "changed_fields": []}


def check_revision(row: Dict[str, Any], line: int) -> None:
    missing = [f for f in REQUIRED if row.get(f) in (None, "")]
    if missing:
        raise ForecastLoadError(f"line {line}: missing {missing}")
    if row["change_type"] not in CHANGE_TYPES:
        raise ForecastLoadError(f"line {line}: change_type is {row['change_type']!r}, expected one of {CHANGE_TYPES}")
    if row.get("data_type", "forecast") != "forecast":
        raise ForecastLoadError(f"line {line}: data_type is {row.get('data_type')!r}, expected 'forecast'")
    if not isinstance(row["revision"], int) or row["revision"] < 1:
        raise ForecastLoadError(f"line {line}: revision must be a whole number >= 1, got {row['revision']!r}")
    if row.get("model_run_time_utc") is not None:
        raise ForecastLoadError(f"line {line}: model_run_time_utc must be null for forecasts")


def load_forecast_revisions(conn, revisions: Iterable[Dict[str, Any]]) -> ForecastLoadResult:
    """Insert new revision lines; skip lines already stored. One transaction."""
    rows: List[Dict[str, Any]] = [normalize_legacy(row, number) for number, row in enumerate(revisions, start=1)]
    for number, row in enumerate(rows, start=1):
        check_revision(row, number)

    inserted = 0
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(SELECT_LOCATIONS_SQL)
        location_ids = dict(cur.fetchall())
        source_ids: Dict[Tuple[str, str], int] = {}
        for number, row in enumerate(rows, start=1):
            if row["location_key"] not in location_ids:
                raise ForecastLoadError(f"line {number}: unknown location_key {row['location_key']!r}")
            source = (row["source"], row["model"])
            if source not in source_ids:
                cur.execute(ENSURE_SOURCE_SQL, source)
                cur.execute(SELECT_SOURCE_SQL, source)
                source_ids[source] = cur.fetchone()[0]
            cur.execute(INSERT_REVISION_SQL, (
                location_ids[row["location_key"]],
                source_ids[source],
                _utc(row["valid_time_utc"], "valid_time_utc", number),
                row["revision"],
                row["change_type"],
                list(row.get("changed_fields") or []),
                row.get("temperature_c"),
                row.get("relative_humidity_pct"),
                row.get("value_fingerprint"),
                row.get("previous_value_fingerprint"),
                _utc(row["first_seen_at_utc"], "first_seen_at_utc", number) if row.get("first_seen_at_utc") else None,
                row.get("first_seen_run_id"),
                row.get("raw_file"),
            ))
            if cur.fetchone() is not None:
                inserted += 1
    return ForecastLoadResult(lines=len(rows), inserted=inserted, already_present=len(rows) - inserted)


def load_from_state_dir(conn, state_dir: Path = DEFAULT_STATE_DIR) -> ForecastLoadResult:
    """Read data/state/forecast_revisions.jsonl (complete lines only) and load it."""
    return load_forecast_revisions(conn, RevisionStore(state_dir).revisions())
