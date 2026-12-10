"""Load ingestion records into PostgreSQL with idempotent UPSERTs.

Status: WRITTEN, tested by tests/test_database_loaders.py (offline) and
tests/test_database_integration.py (needs TEST_DATABASE_URL).

Schema: sql/hajj_schema.sql. Field names: docs/data_contract.md (DRAFT v0.5).

Public functions (each takes an open psycopg connection; see src/database/connection.py):
    sync_reference_rows(conn)              locations, hajj_seasons and weather_sources from
                                           src/ingestion/locations.py and hajj_seasons.py
    upsert_weather_readings(conn, records) historical hourly records (contract sections 3 and 9),
                                           as returned by open_meteo_historical.parse_hourly or
                                           nasa_power.parse_power, or read by read_weather_csv
    upsert_hajj_statistics(conn, records)  GASTAT seasonal records (contract section 10), as
                                           returned by gastat_hajj.normalize or gastat_hajj.read_csv
    read_weather_csv(path)                 season CSV (contract section 3b) -> records

Each upsert returns LoadResult(inserted, updated, unchanged). One call is one transaction:
if any record fails, nothing from that call is written.

UPSERT keys (data contract):
    weather_readings  (location_id, source_id, timestamp_utc); source_id identifies the
                      source AND the model, so ERA5-Land and IFS values never overwrite each other.
    hajj_statistics   (season_id, metric_code, geographic_scope)
A row is updated only when a stored value differs; re-loading the same data changes nothing.

Not done here (by design):
    - Forecast records are rejected: they belong in forecast_revisions (contract section 8),
      whose loader is not written yet.
    - Missing values are not filled, invalid records are kept with their flags.
    - No THI and no risk levels.
"""

import csv
import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from psycopg.types.json import Jsonb

from src.ingestion import hajj_seasons
from src.ingestion.locations import LOCATIONS

HISTORICAL = "historical"
SEASONAL_STATISTIC = "seasonal_statistic"
GASTAT_SCOPE = "hajj_season_total_saudi_arabia"

# Sources produced by the ingestion modules today (source, model, data_type).
KNOWN_WEATHER_SOURCES = (
    ("open-meteo-historical", "era5_land", "historical"),
    ("open-meteo-historical", "ecmwf_ifs", "historical"),
    ("nasa-power", "merra2", "historical"),
    ("open-meteo-forecast", "ecmwf_ifs", "forecast"),
)

# Each source has one elevation meaning (data_contract.md sections 3 and 9). The handoff CSV carries it
# as elevation_m + elevation_kind; the kind must match the source, and the value goes to the matching column.
ELEVATION_BY_SOURCE = {
    ("open-meteo-historical", "era5_land"): (
        "elevation_used_for_downscaling_m", "90 m DEM at requested point (downscaling)"),
    ("nasa-power", "merra2"): ("elevation_reported_m", "reported by API (grid cell)"),
}

WEATHER_REQUIRED = ("location_key", "source", "model", "data_type", "timestamp_utc", "is_valid", "retrieved_at_utc")
STAT_REQUIRED = ("season_key", "metric_code", "metric_value", "geographic_scope", "source", "data_type")


@dataclass(frozen=True)
class LoadResult:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0

    @property
    def total(self) -> int:
        return self.inserted + self.updated + self.unchanged


class LoadError(ValueError):
    """A record breaks the data contract; nothing from the batch is written."""


# ---------------------------------------------------------------- value helpers


def _utc(value: Any, field: str) -> datetime:
    """Timezone-aware datetime in UTC, from a datetime or an ISO 8601 string with an offset."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError as exc:
            raise LoadError(f"{field}: cannot parse {value!r}") from exc
    if not isinstance(value, datetime):
        raise LoadError(f"{field}: expected a datetime, got {type(value).__name__}")
    if value.tzinfo is None:
        raise LoadError(f"{field}: timestamp has no time zone ({value.isoformat()}); UTC is required")
    return value.astimezone(timezone.utc)


def _optional_utc(value: Any, field: str) -> Optional[datetime]:
    return None if value in (None, "") else _utc(value, field)


def _optional_float(value: Any, field: str) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise LoadError(f"{field}: expected a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise LoadError(f"{field}: must be finite, got {value!r}")
    return number


def _bool(value: Any, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if value in ("True", "true", "1"):
        return True
    if value in ("False", "false", "0"):
        return False
    raise LoadError(f"{field}: expected True or False, got {value!r}")


def _issues(value: Any) -> List[str]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        return [part for part in value.split("; ") if part]  # CSV joins with "; " (contract 3b)
    return list(value)


def _date(value: Any) -> Optional[date]:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def _elevation_columns(record: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Elevation values for the two weather_readings columns, with provenance kept.

    Accepts the contract columns directly, or the handoff pair elevation_m + elevation_kind.
    The handoff pair is stored only in the column that matches its kind for that source.
    """
    columns = {
        "elevation_used_for_downscaling_m": _optional_float(
            record.get("elevation_used_for_downscaling_m"), "elevation_used_for_downscaling_m"),
        "elevation_reported_m": _optional_float(record.get("elevation_reported_m"), "elevation_reported_m"),
    }
    if record.get("elevation_m") in (None, ""):
        return columns
    source_key = (record["source"], record["model"])
    if source_key not in ELEVATION_BY_SOURCE:
        raise LoadError(f"elevation_m is given for {source_key}, which has no documented elevation meaning")
    column, expected_kind = ELEVATION_BY_SOURCE[source_key]
    given_kind = record.get("elevation_kind")
    if given_kind in (None, ""):
        raise LoadError(f"elevation_m for {source_key} has no elevation_kind; the kind says what the elevation is")
    if given_kind != expected_kind:
        raise LoadError(f"elevation_kind {given_kind!r} is not the kind for {source_key} ({expected_kind!r})")
    value = _optional_float(record["elevation_m"], "elevation_m")
    if columns[column] is not None and columns[column] != value:
        raise LoadError(f"{column} ({columns[column]}) and elevation_m ({value}) disagree")
    columns[column] = value
    return columns


def season_for(timestamp_utc: datetime) -> Tuple[Optional[str], Optional[int]]:
    """(season key, Dhu al-Hijjah day) when the hour lies in a documented season window, else (None, None).

    Uses the windows of src/ingestion/hajj_seasons.py (8 to 13 Dhu al-Hijjah, local days in Riyadh).
    """
    for season in hajj_seasons.SEASONS.values():
        start, end = hajj_seasons.season_window_utc(season)
        if start <= timestamp_utc < end:
            local_day = timestamp_utc.astimezone(hajj_seasons.LOCAL_TZ).date()
            return season.key, hajj_seasons.dhu_al_hijjah_day(season, local_day)
    return None, None


# ---------------------------------------------------------------- record preparation (no database)


def prepare_weather_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Check one historical record against the contract and return the values to store.

    Raises LoadError for: a missing required field, data_type other than historical, a
    timestamp without a time zone, or a season/day that disagrees with hajj_seasons.py.
    """
    missing = [f for f in WEATHER_REQUIRED if record.get(f) in (None, "")]
    if missing:
        raise LoadError(f"weather record is missing {missing}")
    if record["data_type"] != HISTORICAL:
        raise LoadError(
            f"data_type is {record['data_type']!r}; weather_readings stores historical records only. "
            "Forecasts go to forecast_revisions (data_contract.md section 8)."
        )
    timestamp = _utc(record["timestamp_utc"], "timestamp_utc")
    season_key, day = season_for(timestamp)
    # The handoff CSV names the season season_key; the older contract name is hajj_season. Both are checked.
    for field in ("hajj_season", "season_key"):
        given_season = record.get(field)
        if given_season not in (None, "") and str(given_season) != season_key:
            raise LoadError(f"{field} {given_season!r} does not match the season window of {timestamp.isoformat()} "
                            f"(expected {season_key or 'no documented season'})")
    given_day = record.get("dhu_al_hijjah_day")
    if given_day not in (None, "") and int(given_day) != day:
        raise LoadError(f"dhu_al_hijjah_day {given_day!r} does not match {timestamp.isoformat()} (expected {day})")
    return {
        "location_key": record["location_key"],
        "source_key": (record["source"], record["model"], record["data_type"]),
        "season_key": season_key,
        "dhu_al_hijjah_day": day,
        "timestamp_utc": timestamp,
        "temperature_c": _optional_float(record.get("temperature_c"), "temperature_c"),
        "relative_humidity_pct": _optional_float(record.get("relative_humidity_pct"), "relative_humidity_pct"),
        "is_valid": _bool(record["is_valid"], "is_valid"),
        "quality_issues": _issues(record.get("quality_issues")),
        "grid_cell_latitude": _optional_float(record.get("grid_cell_latitude"), "grid_cell_latitude"),
        "grid_cell_longitude": _optional_float(record.get("grid_cell_longitude"), "grid_cell_longitude"),
        **_elevation_columns(record),
        "retrieved_at_utc": _utc(record["retrieved_at_utc"], "retrieved_at_utc"),
    }


def prepare_statistic_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Check one GASTAT record against contract section 10 and return the values to store."""
    missing = [f for f in STAT_REQUIRED if record.get(f) in (None, "")]
    if missing:
        raise LoadError(f"statistic record is missing {missing}")
    if record["data_type"] != SEASONAL_STATISTIC:
        raise LoadError(f"data_type is {record['data_type']!r}, expected {SEASONAL_STATISTIC!r}")
    if record["geographic_scope"] != GASTAT_SCOPE:
        raise LoadError(
            f"geographic_scope is {record['geographic_scope']!r}; only season totals for Saudi Arabia are "
            "stored, never per-site values (data_contract.md section 10)"
        )
    value = int(record["metric_value"])
    if value < 0:
        raise LoadError(f"metric_value must be non-negative, got {value}")
    season_key = str(record["season_key"])
    if season_key not in hajj_seasons.SEASONS:
        raise LoadError(f"season {season_key!r} is not documented in src/ingestion/hajj_seasons.py")
    return {
        "season_key": season_key,
        "metric_code": record["metric_code"],
        "metric_value": value,
        "unit": record.get("unit") or "pilgrims",
        "geographic_scope": record["geographic_scope"],
        "temporal_scope": record.get("temporal_scope") or "whole Hajj season (not hourly, not daily)",
        "source": record["source"],
        "data_type": record["data_type"],
        # The contract field source_id (official document id) is stored as official_source_id,
        # because source_id is the weather_sources foreign key in this schema.
        "official_source_id": record.get("source_id") or None,
        "source_url": record.get("source_url") or None,
        "source_title": record.get("source_title") or None,
        "source_kind": record.get("source_kind") or None,
        "publication_date": _date(record.get("publication_date")),
        "data_basis": record.get("data_basis") or None,
        "verification_status": record.get("verification_status") or None,
        "metric_context_sources": Jsonb(list(record.get("metric_context_sources") or [])),
        "numeric_presence_sources": Jsonb(list(record.get("numeric_presence_sources") or [])),
        "season_context_sources": Jsonb(list(record.get("season_context_sources") or [])),
        "human_review": record.get("human_review") or None,
        "retrieved_at_utc": _optional_utc(record.get("retrieved_at_utc"), "retrieved_at_utc"),
        "extraction_method": record.get("extraction_method") or None,
    }


def _reject_duplicates(keys: Sequence[Tuple], what: str) -> None:
    seen, duplicates = set(), []
    for key in keys:
        if key in seen:
            duplicates.append(key)
        seen.add(key)
    if duplicates:
        raise LoadError(f"duplicate {what} in one batch: {duplicates[:3]}")


def read_weather_csv(path: Path) -> List[Dict[str, Any]]:
    """Read a season CSV (open_meteo_historical / nasa_power write_season_csv) as records."""
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- database


def sync_reference_rows(conn) -> None:
    """UPSERT locations, Hajj seasons and known weather sources from the ingestion modules."""
    with conn.transaction(), conn.cursor() as cur:
        for loc in LOCATIONS.values():
            cur.execute(
                """
                INSERT INTO locations (location_key, location_name, latitude, longitude, point_role,
                                       coordinate_source, coordinate_source_id, source_feature_type, source_accessed)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (location_key) DO UPDATE SET
                    location_name = EXCLUDED.location_name, latitude = EXCLUDED.latitude,
                    longitude = EXCLUDED.longitude, point_role = EXCLUDED.point_role,
                    coordinate_source = EXCLUDED.coordinate_source,
                    coordinate_source_id = EXCLUDED.coordinate_source_id,
                    source_feature_type = EXCLUDED.source_feature_type,
                    source_accessed = EXCLUDED.source_accessed
                """,
                (loc.key, loc.name, loc.latitude, loc.longitude, loc.point_role, loc.source,
                 loc.source_id, loc.source_feature_type, date.fromisoformat(loc.accessed)),
            )
        for season in hajj_seasons.SEASONS.values():
            cur.execute(
                """
                INSERT INTO hajj_seasons (season_key, hijri_year, gregorian_year, local_start,
                                          local_end_inclusive, day_of_arafah, date_source)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (season_key) DO UPDATE SET
                    hijri_year = EXCLUDED.hijri_year, gregorian_year = EXCLUDED.gregorian_year,
                    local_start = EXCLUDED.local_start, local_end_inclusive = EXCLUDED.local_end_inclusive,
                    day_of_arafah = EXCLUDED.day_of_arafah, date_source = EXCLUDED.date_source
                """,
                (season.key, season.hijri_year, season.day_of_arafah.year, season.local_start,
                 season.local_end, season.day_of_arafah, f"{season.announcement_source}; {season.derivation}"),
            )
        for source_key in KNOWN_WEATHER_SOURCES:
            cur.execute(
                "INSERT INTO weather_sources (source_name, model, data_type) VALUES (%s, %s, %s) "
                "ON CONFLICT (source_name, model, data_type) DO NOTHING",
                source_key,
            )


def _id_map(cur, sql: str) -> Dict[str, int]:
    """{key: id} from a two-column query (key, id)."""
    cur.execute(sql)
    return dict(cur.fetchall())


def _source_id(cur, source_key: Tuple[str, str, str], cache: Dict[Tuple[str, str, str], int]) -> int:
    if source_key not in cache:
        cur.execute(
            "INSERT INTO weather_sources (source_name, model, data_type) VALUES (%s, %s, %s) "
            "ON CONFLICT (source_name, model, data_type) DO NOTHING",
            source_key,
        )
        cur.execute(
            "SELECT source_id FROM weather_sources WHERE source_name = %s AND model = %s AND data_type = %s",
            source_key,
        )
        cache[source_key] = cur.fetchone()[0]
    return cache[source_key]


WEATHER_COLUMNS = (
    "location_id", "source_id", "season_id", "dhu_al_hijjah_day", "timestamp_utc", "temperature_c",
    "relative_humidity_pct", "is_valid", "quality_issues", "grid_cell_latitude", "grid_cell_longitude",
    "elevation_used_for_downscaling_m", "elevation_reported_m", "retrieved_at_utc",
)
_WEATHER_UPDATED = [c for c in WEATHER_COLUMNS if c not in ("location_id", "source_id", "timestamp_utc")]

UPSERT_WEATHER_SQL = f"""
INSERT INTO weather_readings ({", ".join(WEATHER_COLUMNS)})
VALUES ({", ".join(["%s"] * len(WEATHER_COLUMNS))})
ON CONFLICT (location_id, source_id, timestamp_utc) DO UPDATE SET
    {", ".join(f"{c} = EXCLUDED.{c}" for c in _WEATHER_UPDATED)}
WHERE ({", ".join(f"weather_readings.{c}" for c in _WEATHER_UPDATED)})
      IS DISTINCT FROM ({", ".join(f"EXCLUDED.{c}" for c in _WEATHER_UPDATED)})
RETURNING (xmax = 0) AS inserted
"""


def upsert_weather_readings(conn, records: Iterable[Dict[str, Any]]) -> LoadResult:
    """Insert new hours, update changed hours, leave identical hours untouched.

    Requires sync_reference_rows(conn) to have run (locations and seasons must exist).
    """
    prepared = [prepare_weather_record(r) for r in records]
    _reject_duplicates([(p["location_key"], p["source_key"], p["timestamp_utc"]) for p in prepared],
                       "(location, source, model, timestamp_utc)")
    inserted = updated = 0
    with conn.transaction(), conn.cursor() as cur:
        locations = _id_map(cur, "SELECT location_key, location_id FROM locations")
        seasons = _id_map(cur, "SELECT season_key, season_id FROM hajj_seasons")
        sources: Dict[Tuple[str, str, str], int] = {}
        for p in prepared:
            if p["location_key"] not in locations:
                raise LoadError(f"unknown location_key {p['location_key']!r}; run sync_reference_rows first")
            if p["season_key"] is not None and p["season_key"] not in seasons:
                raise LoadError(f"season {p['season_key']!r} is not in hajj_seasons; run sync_reference_rows first")
            row = {
                **p,
                "location_id": locations[p["location_key"]],
                "source_id": _source_id(cur, p["source_key"], sources),
                "season_id": seasons.get(p["season_key"]),
            }
            cur.execute(UPSERT_WEATHER_SQL, [row[c] for c in WEATHER_COLUMNS])
            result = cur.fetchone()
            if result is not None:
                inserted += result[0]
                updated += not result[0]
    return LoadResult(inserted, updated, len(prepared) - inserted - updated)


STAT_COLUMNS = (
    "season_id", "metric_code", "metric_value", "unit", "geographic_scope", "temporal_scope", "source",
    "data_type", "official_source_id", "source_url", "source_title", "source_kind", "publication_date",
    "data_basis", "verification_status", "metric_context_sources", "numeric_presence_sources",
    "season_context_sources", "human_review", "retrieved_at_utc", "extraction_method",
)
_STAT_UPDATED = [c for c in STAT_COLUMNS if c not in ("season_id", "metric_code", "geographic_scope")]

UPSERT_STAT_SQL = f"""
INSERT INTO hajj_statistics ({", ".join(STAT_COLUMNS)})
VALUES ({", ".join(["%s"] * len(STAT_COLUMNS))})
ON CONFLICT (season_id, metric_code, geographic_scope) DO UPDATE SET
    {", ".join(f"{c} = EXCLUDED.{c}" for c in _STAT_UPDATED)}
WHERE ({", ".join(f"hajj_statistics.{c}" for c in _STAT_UPDATED)})
      IS DISTINCT FROM ({", ".join(f"EXCLUDED.{c}" for c in _STAT_UPDATED)})
RETURNING (xmax = 0) AS inserted
"""


def upsert_hajj_statistics(conn, records: Iterable[Dict[str, Any]]) -> LoadResult:
    """UPSERT GASTAT season totals. Requires sync_reference_rows(conn) (seasons must exist)."""
    prepared = [prepare_statistic_record(r) for r in records]
    _reject_duplicates([(p["season_key"], p["metric_code"], p["geographic_scope"]) for p in prepared],
                       "(season_key, metric_code, geographic_scope)")
    inserted = updated = 0
    with conn.transaction(), conn.cursor() as cur:
        seasons = _id_map(cur, "SELECT season_key, season_id FROM hajj_seasons")
        for p in prepared:
            if p["season_key"] not in seasons:
                raise LoadError(f"season {p['season_key']!r} is not in hajj_seasons; run sync_reference_rows first")
            row = {**p, "season_id": seasons[p["season_key"]]}
            cur.execute(UPSERT_STAT_SQL, [row[c] for c in STAT_COLUMNS])
            result = cur.fetchone()
            if result is not None:
                inserted += result[0]
                updated += not result[0]
    return LoadResult(inserted, updated, len(prepared) - inserted - updated)
