"""Collector for the Open-Meteo Historical Weather API.

Status: TESTED (tests/test_open_meteo_historical.py, tests/test_hajj_seasons.py; offline:
local fixtures and a fake HTTP session). Live collection checked on 2026-12-01
(docs/data_sources.md, docs/hajj_season_collection.md).

What it does, for each requested site:
    1. Builds the request: hourly temperature_2m and relative_humidity_2m, timestamps in
       GMT (UTC), an explicit model (default era5_land; see docs/model_selection.md), and
       cell_selection=land.
    2. Calls the API with a timeout. Retries only on network errors, HTTP 429, and HTTP 5xx.
       Other 4xx errors are not retried, because they mean the request itself is wrong.
    3. Parses the response into one record per hour. Every record keeps the model, source,
       units, retrieval time, and the grid cell that produced it. Missing values stay None
       and invalid values are flagged, never filled or dropped. A variable that is null for
       every hour makes the whole response a failure, even with HTTP 200.
    4. Saves the raw response unchanged, with provenance metadata, and a data quality summary.
       For a Hajj season it also keeps only the hours inside the local (Asia/Riyadh) season
       window and checks that every expected hour is present.

Important: values are modeled values for a weather-model grid cell. They are not
measurements from a weather station at the site.

Run from the repository root:
    .venv\\Scripts\\python.exe -m src.ingestion.open_meteo_historical --site all --season 1446
    .venv\\Scripts\\python.exe -m src.ingestion.open_meteo_historical --site mina --start 2024-06-01 --end 2024-06-02
"""

import argparse
import csv
import json
import math
import statistics
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

import requests

from src.ingestion import hajj_seasons
from src.ingestion.locations import LOCATIONS, Location

BASE_URL = "https://archive-api.open-meteo.com/v1/archive"
SOURCE_NAME = "open-meteo-historical"
HOURLY_VARIABLES = ("temperature_2m", "relative_humidity_2m")
# Units confirmed in live responses of 2026-12-01 (hourly_units).
EXPECTED_UNITS = {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%"}

# Model names accepted by /v1/archive (HTTP 200 with data, checked 2026-12-01).
SUPPORTED_MODELS = ("era5_land", "ecmwf_ifs", "era5", "era5_seamless", "best_match")
# Team decision after Task 1.2: ERA5-Land is the primary source for Hajj-season analysis.
DEFAULT_MODEL = "era5_land"
CELL_SELECTION = "land"

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
EARTH_RADIUS_KM = 6371.0088


class OpenMeteoError(Exception):
    """Raised when the API call fails or the response is not usable data."""


# ---------------------------------------------------------------- request


def build_params(location: Location, start_date: date, end_date: date, model: str = DEFAULT_MODEL) -> Dict[str, Any]:
    if end_date < start_date:
        raise ValueError(f"end_date {end_date} is before start_date {start_date}")
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"model {model!r} is not one of {SUPPORTED_MODELS}")
    return {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "GMT",
        "models": model,
        "cell_selection": CELL_SELECTION,
    }


def fetch(
    params: Dict[str, Any],
    session: Optional[requests.Session] = None,
    timeout: float = 30.0,
    max_attempts: int = 3,
    backoff_seconds: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Dict[str, Any]:
    """Call the API. Returns {"url": ..., "status_code": 200, "body": <decoded JSON>}."""
    own_session = session is None
    http = session or requests.Session()
    last_error: Optional[str] = None
    try:
        for attempt in range(1, max_attempts + 1):
            try:
                response = http.get(BASE_URL, params=params, timeout=timeout)
            except requests.RequestException as exc:
                last_error = f"network error: {exc}"
            else:
                if response.status_code == 200:
                    try:
                        body = response.json()
                    except ValueError as exc:
                        raise OpenMeteoError(f"response is not valid JSON: {exc}") from exc
                    return {"url": response.url, "status_code": 200, "body": body}
                reason = _error_reason(response)
                if response.status_code not in RETRYABLE_STATUS:
                    raise OpenMeteoError(f"HTTP {response.status_code}: {reason}")
                last_error = f"HTTP {response.status_code}: {reason}"
            if attempt < max_attempts:
                sleep(backoff_seconds * attempt)
    finally:
        if own_session:
            http.close()
    raise OpenMeteoError(f"failed after {max_attempts} attempts; last error: {last_error}")


def _error_reason(response: requests.Response) -> str:
    try:
        return str(response.json().get("reason", response.text[:200]))
    except (ValueError, AttributeError):
        return response.text[:200]


# ---------------------------------------------------------------- geometry


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle (haversine) distance in kilometres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def grid_cell_info(location: Location, body: Dict[str, Any], model: str) -> Dict[str, Any]:
    """Requested point versus the grid cell the API used."""
    grid_lat, grid_lon = body.get("latitude"), body.get("longitude")
    distance = None
    if isinstance(grid_lat, (int, float)) and isinstance(grid_lon, (int, float)):
        distance = round(distance_km(location.latitude, location.longitude, grid_lat, grid_lon), 2)
    return {
        "requested_latitude": location.latitude,
        "requested_longitude": location.longitude,
        "grid_cell_latitude": grid_lat,
        "grid_cell_longitude": grid_lon,
        "distance_requested_to_grid_cell_km": distance,
        # Per the Open-Meteo docs this is the 90 m DEM elevation used for statistical
        # downscaling, not the grid cell's own elevation.
        "elevation_used_for_downscaling_m": body.get("elevation"),
        "model": model,
        "cell_selection": CELL_SELECTION,
    }


# ---------------------------------------------------------------- parsing and validation


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_values(temperature: Any, humidity: Any) -> List[str]:
    """Return quality issues for one hour. An empty list means the record is valid.

    Only rules that are documented are applied: the value must be present, numeric,
    and finite, and humidity must be within 0-100 %. No temperature range is applied
    yet (docs/data_quality.md requires the range and its reason to be documented first).
    """
    issues = []
    for field, value in (("temperature_c", temperature), ("relative_humidity_pct", humidity)):
        if value is None:
            issues.append(f"{field}: missing")
        elif not _is_number(value):
            issues.append(f"{field}: not a finite number ({value!r})")
    if _is_number(humidity) and not 0 <= humidity <= 100:
        issues.append(f"relative_humidity_pct: outside 0-100 ({humidity!r})")
    return issues


def parse_hourly(
    body: Dict[str, Any], location: Location, retrieved_at_utc: datetime, model: str
) -> List[Dict[str, Any]]:
    """Turn the API JSON into one record per hour.

    Structural and validity checks (raise OpenMeteoError): not an error body, UTC offset is
    0, units match EXPECTED_UNITS, all hourly arrays have the same length, at least one hour,
    timestamps parse, and no requested variable is null for every hour (an all-null variable
    means the model has no data for this period, even when the HTTP status is 200).
    Value checks (flag, do not raise): see check_values.
    """
    if body.get("error"):
        raise OpenMeteoError(f"API error: {body.get('reason')}")
    if body.get("utc_offset_seconds") != 0:
        raise OpenMeteoError(f"expected utc_offset_seconds 0, got {body.get('utc_offset_seconds')!r}")

    hourly = body.get("hourly")
    units = body.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        raise OpenMeteoError("response has no 'hourly' or 'hourly_units' object")

    for field, unit in EXPECTED_UNITS.items():
        if field not in hourly:
            raise OpenMeteoError(f"missing hourly field {field!r}")
        if units.get(field) != unit:
            raise OpenMeteoError(f"unit for {field!r} is {units.get(field)!r}, expected {unit!r}")

    lengths = {field: len(hourly[field]) for field in EXPECTED_UNITS}
    if len(set(lengths.values())) != 1:
        raise OpenMeteoError(f"hourly arrays have different lengths: {lengths}")
    if lengths["time"] == 0:
        raise OpenMeteoError("response contains no hours")
    for variable in HOURLY_VARIABLES:
        if all(value is None for value in hourly[variable]):
            raise OpenMeteoError(
                f"all {lengths['time']} values of {variable!r} are null for model {model!r}; "
                "the model has no data for this period"
            )

    cell = grid_cell_info(location, body, model)
    records = []
    for i, time_text in enumerate(hourly["time"]):
        try:
            timestamp = datetime.fromisoformat(time_text).replace(tzinfo=timezone.utc)
        except (TypeError, ValueError) as exc:
            raise OpenMeteoError(f"cannot parse timestamp {time_text!r}") from exc
        temperature = hourly["temperature_2m"][i]
        humidity = hourly["relative_humidity_2m"][i]
        issues = check_values(temperature, humidity)
        records.append(
            {
                "location_key": location.key,
                "source": SOURCE_NAME,
                "model": model,
                "data_type": "historical",
                "timestamp_utc": timestamp,
                "temperature_c": temperature,
                "relative_humidity_pct": humidity,
                "is_valid": not issues,
                "quality_issues": issues,
                "grid_cell_latitude": cell["grid_cell_latitude"],
                "grid_cell_longitude": cell["grid_cell_longitude"],
                "elevation_used_for_downscaling_m": cell["elevation_used_for_downscaling_m"],
                "retrieved_at_utc": retrieved_at_utc,
            }
        )
    return records


# ---------------------------------------------------------------- season window


def filter_window(records: Iterable[Dict[str, Any]], start_utc: datetime, end_utc: datetime) -> List[Dict[str, Any]]:
    """Keep records with start_utc <= timestamp_utc < end_utc."""
    return [r for r in records if start_utc <= r["timestamp_utc"] < end_utc]


def missing_hours(records: Iterable[Dict[str, Any]], start_utc: datetime, end_utc: datetime) -> List[datetime]:
    """Expected UTC hours in [start_utc, end_utc) that have no record."""
    present = {r["timestamp_utc"] for r in records}
    hours = []
    t = start_utc
    while t < end_utc:
        if t not in present:
            hours.append(t)
        t += timedelta(hours=1)
    return hours


# ---------------------------------------------------------------- quality summary and statistics


def quality_summary(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Counts for the data quality report. Works on records from one or several sites and models.

    Duplicates are counted per (model, location, timestamp), so the same hour from two
    different models is not a duplicate.
    """
    records = list(records)
    fields = ("temperature_c", "relative_humidity_pct")
    missing = {f: sum(1 for r in records if r[f] is None) for f in fields}
    invalid = {
        f: sum(1 for r in records if any(i.startswith(f"{f}:") and not i.endswith("missing") for i in r["quality_issues"]))
        for f in fields
    }
    per_location: Dict[str, Dict[str, int]] = {}
    per_model: Dict[str, Dict[str, Dict[str, int]]] = {}
    seen = set()
    duplicates = 0
    for r in records:
        for stats in (
            per_location.setdefault(r["location_key"], {"received": 0, "valid": 0}),
            per_model.setdefault(r.get("model", "unknown"), {}).setdefault(r["location_key"], {"received": 0, "valid": 0}),
        ):
            stats["received"] += 1
            stats["valid"] += int(r["is_valid"])
        key = (r.get("model"), r["location_key"], r["timestamp_utc"])
        duplicates += key in seen
        seen.add(key)
    timestamps = [r["timestamp_utc"] for r in records]
    retrieved = sorted({r["retrieved_at_utc"] for r in records})
    return {
        "sources": sorted({r["source"] for r in records}),
        "models": sorted({r.get("model", "unknown") for r in records}),
        "records_received": len(records),
        "records_valid": sum(1 for r in records if r["is_valid"]),
        "records_with_issues": sum(1 for r in records if not r["is_valid"]),
        "missing_values": missing,
        "invalid_values": invalid,
        "duplicate_timestamps": duplicates,
        "first_timestamp_utc": min(timestamps).isoformat() if timestamps else None,
        "last_timestamp_utc": max(timestamps).isoformat() if timestamps else None,
        "retrieved_at_utc": [t.isoformat() for t in retrieved],
        "records_per_location": per_location,
        "records_per_model_and_location": per_model,
    }


def descriptive_stats(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Min, mean, max of temperature and humidity over valid records (no thresholds, no risk levels)."""
    valid = [r for r in records if r["is_valid"]]

    def describe(field):
        values = [r[field] for r in valid]
        if not values:
            return {"min": None, "mean": None, "max": None}
        return {"min": min(values), "mean": round(statistics.fmean(values), 2), "max": max(values)}

    return {"valid_hours": len(valid), "temperature_c": describe("temperature_c"),
            "relative_humidity_pct": describe("relative_humidity_pct")}


# ---------------------------------------------------------------- saving


def raw_file_name(model: str, location_key: str, start_date: str, end_date: str) -> str:
    return f"open_meteo_historical_{model}_{location_key}_{start_date}_{end_date}.json"


def save_raw(
    output_dir: Path,
    location: Location,
    params: Dict[str, Any],
    result: Dict[str, Any],
    retrieved_at_utc: datetime,
    purpose: str,
    extra_metadata: Optional[Dict[str, Any]] = None,
) -> Path:
    """Save the raw response unchanged, inside an envelope that records provenance."""
    output_dir.mkdir(parents=True, exist_ok=True)
    model = params["models"]
    path = output_dir / raw_file_name(model, location.key, params["start_date"], params["end_date"])
    metadata = {
        "source": SOURCE_NAME,
        "model": model,
        "purpose": purpose,
        "endpoint": BASE_URL,
        "request_url": result["url"],
        "request_params": params,
        "http_status": result["status_code"],
        "retrieved_at_utc": retrieved_at_utc.isoformat(),
        "location_key": location.key,
        "location_name": location.name,
        "location_point_role": location.point_role,
        "location_coordinate_source": (
            f"{location.source} {location.source_id}, {location.source_feature_type}, accessed {location.accessed}"
        ),
        "grid_cell": grid_cell_info(location, result["body"], model),
        "value_meaning": "modeled values for a weather-model grid cell, not station measurements",
        "note": "The 'response' object is the API body exactly as returned.",
    }
    metadata.update(extra_metadata or {})
    path.write_text(json.dumps({"metadata": metadata, "response": result["body"]}, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return path


def save_json(path: Path, content: Dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path


CSV_COLUMNS = [
    "hajj_season", "dhu_al_hijjah_day", "location_key", "source", "model", "data_type",
    "timestamp_utc", "timestamp_riyadh", "temperature_c", "relative_humidity_pct",
    "is_valid", "quality_issues", "grid_cell_latitude", "grid_cell_longitude",
    "elevation_used_for_downscaling_m", "retrieved_at_utc",
]


def write_season_csv(path: Path, records: List[Dict[str, Any]], season: "hajj_seasons.HajjSeason") -> Path:
    """Hourly records with both UTC and Riyadh timestamps (ISO 8601 with explicit offsets)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for r in records:
            local = r["timestamp_utc"].astimezone(hajj_seasons.LOCAL_TZ)
            writer.writerow({
                "hajj_season": season.key,
                "dhu_al_hijjah_day": hajj_seasons.dhu_al_hijjah_day(season, local.date()),
                "location_key": r["location_key"], "source": r["source"], "model": r["model"],
                "data_type": r["data_type"],
                "timestamp_utc": r["timestamp_utc"].isoformat(), "timestamp_riyadh": local.isoformat(),
                "temperature_c": r["temperature_c"], "relative_humidity_pct": r["relative_humidity_pct"],
                "is_valid": r["is_valid"], "quality_issues": "; ".join(r["quality_issues"]),
                "grid_cell_latitude": r["grid_cell_latitude"], "grid_cell_longitude": r["grid_cell_longitude"],
                "elevation_used_for_downscaling_m": r["elevation_used_for_downscaling_m"],
                "retrieved_at_utc": r["retrieved_at_utc"].isoformat(),
            })
    return path


# ---------------------------------------------------------------- collection runs


def collect_season(
    season: "hajj_seasons.HajjSeason",
    site_keys: List[str],
    model: str,
    raw_dir: Path,
    session: Optional[requests.Session] = None,
) -> Dict[str, Any]:
    """Collect one Hajj season for several sites. Returns records, per-site checks, and failures."""
    start_utc, end_utc = hajj_seasons.season_window_utc(season)
    api_start, api_end = hajj_seasons.api_date_range(start_utc, end_utc)
    expected = hajj_seasons.expected_hours(start_utc, end_utc)
    window_meta = {
        "hajj_season": {
            "key": season.key, "hijri_year": season.hijri_year,
            "local_timezone": hajj_seasons.LOCAL_TIMEZONE_NAME,
            "local_start": season.local_start.isoformat(), "local_end_inclusive": season.local_end.isoformat(),
            "window_start_utc": start_utc.isoformat(), "window_end_utc_exclusive": end_utc.isoformat(),
            "expected_hours": expected,
            "day_of_arafah": season.day_of_arafah.isoformat(),
            "date_source": season.announcement_source, "umm_al_qura_check": hajj_seasons.UMM_AL_QURA_SOURCE,
            "derivation": season.derivation,
        }
    }
    kept: List[Dict[str, Any]] = []
    sites: Dict[str, Any] = {}
    failures: Dict[str, str] = {}
    for key in site_keys:
        location = LOCATIONS[key]
        params = build_params(location, api_start, api_end, model)
        retrieved_at = datetime.now(timezone.utc)
        try:
            result = fetch(params, session=session)
            records = parse_hourly(result["body"], location, retrieved_at, model)
            window = filter_window(records, start_utc, end_utc)
            if window and all(r["temperature_c"] is None for r in window):
                raise OpenMeteoError("temperature is null for every hour inside the season window")
        except OpenMeteoError as exc:
            failures[key] = str(exc)
            continue
        gaps = missing_hours(window, start_utc, end_utc)
        path = save_raw(raw_dir, location, params, result, retrieved_at,
                        purpose=f"Hajj season {season.key} AH collection", extra_metadata=window_meta)
        sites[key] = {
            "raw_file": str(path),
            "hours_returned_by_api": len(records),
            "hours_in_season_window": len(window),
            "expected_hours": expected,
            "complete": not gaps and len(window) == expected,
            "missing_hours_utc": [h.isoformat() for h in gaps],
            "grid_cell": grid_cell_info(location, result["body"], model),
            "statistics": descriptive_stats(window),
        }
        kept.extend(window)
    return {"season": window_meta["hajj_season"], "model": model, "records": kept, "sites": sites,
            "failures": failures}


def shared_grid_cells(sites: Dict[str, Any]) -> List[List[str]]:
    """Groups of sites that use the same grid cell (only groups with more than one site)."""
    groups: Dict[tuple, List[str]] = {}
    for key, info in sites.items():
        cell = (info["grid_cell"]["grid_cell_latitude"], info["grid_cell"]["grid_cell_longitude"])
        groups.setdefault(cell, []).append(key)
    return [sorted(v) for v in groups.values() if len(v) > 1]


# ---------------------------------------------------------------- command line


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch hourly historical weather from Open-Meteo.")
    parser.add_argument("--site", required=True, nargs="+", choices=sorted(LOCATIONS) + ["all"])
    parser.add_argument("--model", default=DEFAULT_MODEL, choices=SUPPORTED_MODELS,
                        help=f"weather model (default: {DEFAULT_MODEL})")
    period = parser.add_mutually_exclusive_group(required=True)
    period.add_argument("--season", choices=sorted(hajj_seasons.SEASONS), help="Hajj season (Hijri year)")
    period.add_argument("--start", type=date.fromisoformat, help="YYYY-MM-DD (UTC date), use with --end")
    parser.add_argument("--end", type=date.fromisoformat, help="YYYY-MM-DD (UTC date)")
    parser.add_argument("--out", default="data/raw", type=Path, help="raw output folder (default: data/raw)")
    parser.add_argument("--report-dir", type=Path, default=None,
                        help="folder for the season quality report and statistics (default: same as --out)")
    parser.add_argument("--purpose", default="historical collection", help="free text stored in the metadata")
    args = parser.parse_args(argv)
    if args.start and not args.end:
        parser.error("--start requires --end")

    keys = sorted(LOCATIONS) if "all" in args.site else list(dict.fromkeys(args.site))
    if args.season:
        return _run_season(args, keys)
    return _run_dates(args, keys)


def _run_season(args: argparse.Namespace, keys: List[str]) -> int:
    season = hajj_seasons.SEASONS[args.season]
    report_dir = args.report_dir or args.out
    with requests.Session() as session:
        run = collect_season(season, keys, args.model, args.out, session=session)
    for key, info in run["sites"].items():
        print(f"[{key}] hours in window {info['hours_in_season_window']}/{info['expected_hours']} "
              f"complete={info['complete']} grid cell {info['grid_cell']['grid_cell_latitude']}, "
              f"{info['grid_cell']['grid_cell_longitude']} ({info['grid_cell']['distance_requested_to_grid_cell_km']} km)")
    for key, error in run["failures"].items():
        print(f"ERROR [{key}]: {error}")
    if not run["records"]:
        return 1
    stem = f"hajj_{season.key}_{args.model}"
    csv_path = write_season_csv(args.out / f"{stem}_hourly.csv", run["records"], season)
    report = {
        "purpose": f"Hajj season {season.key} AH collection with model {args.model}",
        "season": run["season"],
        "model": args.model,
        "quality_summary": quality_summary(run["records"]),
        "sites": {k: {kk: vv for kk, vv in v.items() if kk != "raw_file"} for k, v in run["sites"].items()},
        "sites_sharing_a_grid_cell": shared_grid_cells(run["sites"]),
        "failures": run["failures"],
        "hourly_csv_local_only": str(csv_path),
    }
    report_path = save_json(report_dir / f"{stem}_quality_report.json", report)
    print(f"hourly CSV: {csv_path}")
    print(f"quality report: {report_path}")
    print(json.dumps(report["quality_summary"], indent=2, ensure_ascii=False))
    incomplete = [k for k, v in run["sites"].items() if not v["complete"]]
    return 1 if run["failures"] or incomplete else 0


def _run_dates(args: argparse.Namespace, keys: List[str]) -> int:
    all_records: List[Dict[str, Any]] = []
    params: Dict[str, Any] = {}
    failures = 0
    with requests.Session() as session:
        for key in keys:
            location = LOCATIONS[key]
            params = build_params(location, args.start, args.end, args.model)
            retrieved_at = datetime.now(timezone.utc)
            try:
                result = fetch(params, session=session)
                records = parse_hourly(result["body"], location, retrieved_at, args.model)
            except OpenMeteoError as exc:
                print(f"ERROR [{key}]: {exc}")
                failures += 1
                continue
            path = save_raw(args.out, location, params, result, retrieved_at, args.purpose)
            cell = grid_cell_info(location, result["body"], args.model)
            print(f"[{key}] saved {path} | records {len(records)} | grid cell "
                  f"{cell['grid_cell_latitude']}, {cell['grid_cell_longitude']} "
                  f"({cell['distance_requested_to_grid_cell_km']} km from requested point)")
            all_records.extend(records)

    if all_records:
        summary = quality_summary(all_records)
        path = save_json(
            (args.report_dir or args.out)
            / f"open_meteo_historical_{args.model}_quality_summary_{params['start_date']}_{params['end_date']}.json",
            {"purpose": args.purpose, **summary},
        )
        print(f"quality summary saved: {path}")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
