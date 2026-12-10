"""Command line: load season CSVs and GASTAT statistics into PostgreSQL.

Status: WRITTEN, tested by tests/test_database_integration.py (needs TEST_DATABASE_URL).

Reads DATABASE_URL from the environment (src/database/connection.py). Examples (PowerShell):
    .venv\\Scripts\\python.exe -m src.database.load --weather-csv data/samples/hajj_1446_era5_land_arafah_day_sample.csv
    .venv\\Scripts\\python.exe -m src.database.load --gastat-csv data/samples/gastat_hajj_statistics.csv
    .venv\\Scripts\\python.exe -m src.database.load --weather-csv data/raw/hajj_1446_era5_land_hourly.csv --gastat-csv data/samples/gastat_hajj_statistics.csv

Every file is loaded in its own transaction; running the same command again inserts nothing.
Prints one JSON summary. Exit code 0 on success, 1 on any error.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from src.database.connection import connect, database_url, redact_url
from src.database.loaders import read_weather_csv, sync_reference_rows, upsert_hajj_statistics, upsert_weather_readings
from src.ingestion import gastat_hajj


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weather-csv", type=Path, action="append", default=[],
                        help="historical season CSV (repeatable)")
    parser.add_argument("--gastat-csv", type=Path, action="append", default=[],
                        help="GASTAT statistics CSV written by src.ingestion.gastat_hajj (repeatable)")
    args = parser.parse_args(argv)
    if not args.weather_csv and not args.gastat_csv:
        parser.error("give at least one --weather-csv or --gastat-csv")

    summary = {"files": []}
    try:
        url = database_url()
        summary["database"] = redact_url(url)
        with connect(url) as conn:
            sync_reference_rows(conn)
            for path in args.weather_csv:
                result = upsert_weather_readings(conn, read_weather_csv(path))
                summary["files"].append({"file": str(path), "table": "weather_readings", **result.__dict__})
            for path in args.gastat_csv:
                records = gastat_hajj.read_csv(path)
                if not records:
                    raise ValueError(f"{path}: no GASTAT records (missing file or earlier format)")
                result = upsert_hajj_statistics(conn, records)
                summary["files"].append({"file": str(path), "table": "hajj_statistics", **result.__dict__})
    except Exception as exc:  # report and exit non-zero; the open transaction was rolled back
        summary["error"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(summary, indent=2))
        return 1
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
