"""Read-only database check for the dashboard: coverage, integrity, duplicates and THI.

Status: WRITTEN, not yet run against the live database (run it locally, see docs/dashboard_redesign.md).

It only runs SELECT statements, in a read-only session, and never prints the connection string.
Use it before and after loading data, and paste its JSON output into the report.

    .venv\\Scripts\\python.exe -m scripts.dashboard_database_check
    .venv\\Scripts\\python.exe -m scripts.dashboard_database_check --json-out data\\samples\\db_check.json

Exit code 0 when every check passes, 1 when a check fails, 2 when the database cannot be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

from src.database.connection import connect, redact_url, database_url
from src.ingestion.hajj_seasons import SEASONS, season_window_utc, expected_hours
from src.processing.calculate_thi import calculate_thi

HISTORICAL = ("open-meteo-historical", "era5_land")
NASA = ("nasa-power", "merra2")
SITE_KEYS = ["mina", "muzdalifah", "arafat"]
SCHEDULER_LOG = Path("data/state/scheduler_runs.jsonl")

SEASON_COVERAGE_SQL = """
    SELECT l.location_key,
           COUNT(*) AS readings,
           COUNT(DISTINCT w.timestamp_utc) AS distinct_hours,
           COUNT(h.thi_value) AS readings_with_thi
    FROM weather_readings w
    JOIN locations l ON l.location_id = w.location_id
    JOIN weather_sources s ON s.source_id = w.source_id
    LEFT JOIN heat_stress_results h ON h.weather_id = w.weather_id
    WHERE w.is_valid = TRUE
      AND s.source_name = %s AND s.model = %s
      AND w.timestamp_utc >= %s AND w.timestamp_utc < %s
    GROUP BY l.location_key;
"""

SOURCE_TOTALS_SQL = """
    SELECT s.source_name, s.model, COUNT(*) AS rows_total,
           COUNT(*) FILTER (WHERE NOT w.is_valid) AS invalid_rows,
           MIN(w.timestamp_utc) AS first_utc, MAX(w.timestamp_utc) AS last_utc
    FROM weather_readings w
    JOIN weather_sources s ON s.source_id = w.source_id
    GROUP BY s.source_name, s.model
    ORDER BY s.source_name, s.model;
"""

INTEGRITY_SQL = {
    "weather_readings_without_location": """
        SELECT COUNT(*) FROM weather_readings w
        LEFT JOIN locations l ON l.location_id = w.location_id WHERE l.location_id IS NULL;""",
    "weather_readings_without_source": """
        SELECT COUNT(*) FROM weather_readings w
        LEFT JOIN weather_sources s ON s.source_id = w.source_id WHERE s.source_id IS NULL;""",
    "thi_rows_without_reading": """
        SELECT COUNT(*) FROM heat_stress_results h
        LEFT JOIN weather_readings w ON w.weather_id = h.weather_id WHERE w.weather_id IS NULL;""",
    "thi_rows_from_invalid_readings": """
        SELECT COUNT(*) FROM heat_stress_results h
        JOIN weather_readings w ON w.weather_id = h.weather_id WHERE NOT w.is_valid;""",
    "forecast_revisions_without_location": """
        SELECT COUNT(*) FROM forecast_revisions f
        LEFT JOIN locations l ON l.location_id = f.location_id WHERE l.location_id IS NULL;""",
    "duplicate_weather_keys": """
        SELECT (SELECT COUNT(*) FROM weather_readings) - (SELECT COUNT(*) FROM (
            SELECT DISTINCT location_id, source_id, timestamp_utc FROM weather_readings) k);""",
}

THI_ROWS_SQL = """
    SELECT w.temperature_c, w.relative_humidity_pct, h.thi_value
    FROM heat_stress_results h
    JOIN weather_readings w ON w.weather_id = h.weather_id
    WHERE w.is_valid = TRUE;
"""

VALID_WITHOUT_THI_SQL = """
    SELECT COUNT(*) FROM weather_readings w
    LEFT JOIN heat_stress_results h ON h.weather_id = w.weather_id
    WHERE w.is_valid = TRUE AND h.weather_id IS NULL;
"""

TABLE_COUNTS_SQL = """
    SELECT 'locations' AS table_name, COUNT(*) FROM locations
    UNION ALL SELECT 'weather_sources', COUNT(*) FROM weather_sources
    UNION ALL SELECT 'weather_readings', COUNT(*) FROM weather_readings
    UNION ALL SELECT 'heat_stress_results', COUNT(*) FROM heat_stress_results
    UNION ALL SELECT 'forecast_revisions', COUNT(*) FROM forecast_revisions
    UNION ALL SELECT 'hajj_statistics', COUNT(*) FROM hajj_statistics
    UNION ALL SELECT 'ingestion_runs', COUNT(*) FROM ingestion_runs;
"""


def _rows(cursor, sql: str, params=None) -> List[tuple]:
    cursor.execute(sql, params)
    return cursor.fetchall()


def season_coverage(cursor, source: tuple, label: str) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for season in SEASONS.values():
        start, end = season_window_utc(season)
        expected = expected_hours(start, end)
        per_site = {key: {"expected_hours": expected, "readings": 0, "distinct_hours": 0, "with_thi": 0}
                    for key in SITE_KEYS}
        for key, readings, hours, with_thi in _rows(cursor, SEASON_COVERAGE_SQL, (*source, start, end)):
            per_site[key].update(readings=readings, distinct_hours=hours, with_thi=with_thi)
        for key in SITE_KEYS:
            info = per_site[key]
            info["complete"] = info["distinct_hours"] == expected
        result[f"{season.key} AH / {season.local_start.year}"] = per_site
    return {"source": label, "seasons": result}


def thi_recalculation(cursor) -> Dict[str, Any]:
    checked = 0
    mismatches = 0
    worst = 0.0
    for temperature, humidity, stored in _rows(cursor, THI_ROWS_SQL):
        checked += 1
        expected = calculate_thi(float(temperature), float(humidity))
        diff = abs(float(stored) - expected)
        worst = max(worst, diff)
        # Stored values are rounded half up to 3 decimals (src/processing/store_thi.py).
        if diff > 0.0005 + 1e-9:
            mismatches += 1
    return {"checked": checked, "mismatches": mismatches, "largest_difference": round(worst, 6)}


def last_scheduler_run(path: Path = SCHEDULER_LOG) -> Any:
    if not path.exists():
        return None
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        return None
    record = json.loads(lines[-1])
    return {
        "started_at_utc": record.get("started_at_utc"),
        "finished_at_utc": record.get("finished_at_utc"),
        "ok": record.get("ok"),
        "steps": {name: step.get("status") for name, step in record.get("steps", {}).items()},
    }


def run_checks(conn) -> Dict[str, Any]:
    conn.read_only = True
    report: Dict[str, Any] = {"checks": {}, "failures": []}
    with conn.cursor() as cursor:
        report["table_counts"] = {name: count for name, count in _rows(cursor, TABLE_COUNTS_SQL)}
        report["sources"] = [
            {"source": s, "model": m, "rows": n, "invalid": bad, "first_utc": str(a), "last_utc": str(b)}
            for s, m, n, bad, a, b in _rows(cursor, SOURCE_TOTALS_SQL)
        ]
        report["historical_season_coverage"] = season_coverage(cursor, HISTORICAL, "open-meteo-historical/era5_land")
        report["nasa_power_season_coverage"] = season_coverage(cursor, NASA, "nasa-power/merra2")
        for name, sql in INTEGRITY_SQL.items():
            value = _rows(cursor, sql)[0][0]
            report["checks"][name] = value
            if value != 0:
                report["failures"].append(f"{name} = {value} (expected 0)")
        valid_without = _rows(cursor, VALID_WITHOUT_THI_SQL)[0][0]
        report["checks"]["valid_readings_without_thi"] = valid_without
        if valid_without != 0:
            report["failures"].append(f"valid_readings_without_thi = {valid_without} (expected 0 after store_thi)")
        report["thi_recalculation"] = thi_recalculation(cursor)
        if report["thi_recalculation"]["mismatches"]:
            report["failures"].append(
                f"{report['thi_recalculation']['mismatches']} stored THI values differ from the formula")
    report["scheduler_last_run"] = last_scheduler_run()
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json-out", type=Path, help="also write the report to this file")
    args = parser.parse_args(argv)
    try:
        url = database_url()
        with connect(url) as conn:
            report = run_checks(conn)
        report["database"] = redact_url(url)
    except Exception as exc:  # report the error type only; the URL is never printed
        print(json.dumps({"error": type(exc).__name__, "message": "database not readable"}, indent=2))
        return 2
    text = json.dumps(report, indent=2, ensure_ascii=False, default=str)
    print(text)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text, encoding="utf-8")
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
