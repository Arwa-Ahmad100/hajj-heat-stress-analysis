"""Collector for the Open-Meteo Weather Forecast API.

Status: TESTED (tests/test_open_meteo_forecast.py, tests/test_forecast_revisions.py,
tests/test_http_client.py; offline). Live collection checked on 2026-12-01
(docs/forecast_collection.md).

What one collection run does:
    1. For each site, request hourly temperature_2m and relative_humidity_2m with an explicit
       model (default ecmwf_ifs), timezone=GMT, cell_selection=land, and forecast_hours=72
       (72 hourly steps starting at the current UTC hour).
    2. Read Open-Meteo's per-model metadata (meta.json) before and after the request. It is
       saved as CONTEXT only (the latest run the server reported), never as the run time of
       the values.
    3. Validate the response (units, UTC, array lengths, duplicates, grid cell, all-null) and
       turn it into one forecast record per valid hour.
    4. Save the raw response unchanged with provenance metadata (data/raw/, not in Git).
    5. Write a data quality summary for the run.
    6. Compare with earlier collections and append only new or changed forecast values to the
       revision store (src/ingestion/forecast_revisions.py).

Three different times (never mixed):
    valid_time_utc      the hour the forecast value describes
    retrieved_at_utc    when this collector received the response
    model_run_time_utc  the model initialisation time. ALWAYS null here: the Forecast API
                        response does not report it, and the forecast is stitched from
                        successive runs, so no single run time is reliable per hour.
Derived per record: hours_after_retrieval (valid - retrieved; not a lead time) and
time_relation (past / current / future relative to retrieved_at_utc).

Run from the repository root:
    .venv\\Scripts\\python.exe -m src.ingestion.open_meteo_forecast --site all
"""

import argparse
import json
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import requests

from src.ingestion.forecast_revisions import RevisionStore, snapshot_fingerprint
from src.ingestion.http_client import ApiRequestError, fetch_json
from src.ingestion.locations import LOCATIONS, Location
from src.ingestion.open_meteo_historical import check_values, distance_km

BASE_URL = "https://api.open-meteo.com/v1/forecast"
# Per-model metadata. The pattern is linked from https://open-meteo.com/en/docs/model-updates
# and was checked live on 2026-12-01 for ecmwf_ifs and ecmwf_ifs025 (best_match has none).
META_URL_TEMPLATE = "https://api.open-meteo.com/data/{model}/static/meta.json"
SOURCE_NAME = "open-meteo-forecast"
DATA_TYPE = "forecast"
HOURLY_VARIABLES = ("temperature_2m", "relative_humidity_2m")
EXPECTED_UNITS = {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%"}

# Model names accepted by /v1/forecast with data (checked live 2026-12-01).
SUPPORTED_MODELS = ("ecmwf_ifs", "ecmwf_ifs025", "best_match")
# ECMWF IFS HRES 9 km: one named model (clear provenance) from the same family as the
# historical comparison model. Native output is hourly up to 90 h (ECMWF API docs).
DEFAULT_MODEL = "ecmwf_ifs"
# forecast_hours uses "the current hour" as reference (Forecast API docs); forecast_days uses
# 00:00 UTC today. Live check 2026-12-01 07:21 UTC: forecast_hours=72 returned 07:00 .. +71 h.
# 72 h stays inside the 90 h hourly range of IFS HRES.
DEFAULT_FORECAST_HOURS = 72
MAX_FORECAST_HOURS = 384  # API limit (HTTP 400 "Allowed range 0 to 384" for 385, checked live)
CELL_SELECTION = "land"
# Technical sanity guard, not a scientific threshold: a grid cell this far from the
# requested point means the request or response is wrong (observed distances: 1.6-5.7 km).
MAX_GRID_DISTANCE_KM = 50.0

log = logging.getLogger(__name__)


class ForecastError(Exception):
    """The response is not usable forecast data."""


# ---------------------------------------------------------------- request


def build_params(location: Location, model: str = DEFAULT_MODEL,
                 forecast_hours: int = DEFAULT_FORECAST_HOURS) -> Dict[str, Any]:
    """Request `forecast_hours` hourly steps starting at the current UTC hour (no past hours)."""
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"model {model!r} is not one of {SUPPORTED_MODELS}")
    if isinstance(forecast_hours, bool) or not isinstance(forecast_hours, int) or not 1 <= forecast_hours <= MAX_FORECAST_HOURS:
        raise ValueError(f"forecast_hours must be an integer 1-{MAX_FORECAST_HOURS}, got {forecast_hours!r}")
    return {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "GMT",
        "models": model,
        "cell_selection": CELL_SELECTION,
        "forecast_hours": forecast_hours,
    }


def time_relation(valid_time_utc: datetime, retrieved_at_utc: datetime) -> str:
    """Where a valid hour lies relative to the collection time.

    current: the hour slot that contains the retrieval time (valid <= retrieved < valid + 1 h).
             The value is an instant value at the full hour, so it is already some minutes old.
    future:  valid time after the retrieval time.
    past:    the whole hour slot ended before the retrieval time.
    """
    if valid_time_utc > retrieved_at_utc:
        return "future"
    if retrieved_at_utc < valid_time_utc + timedelta(hours=1):
        return "current"
    return "past"


def fetch_model_metadata(model: str, session: Optional[requests.Session] = None) -> Dict[str, Any]:
    """Latest-run information the server reports for a model. Never raises (context only)."""
    url = META_URL_TEMPLATE.format(model=model)
    try:
        body = fetch_json(url, {}, session=session, max_attempts=1)["body"]
    except ApiRequestError as exc:
        return {"url": url, "available": False, "error": str(exc)}

    def as_utc(key):
        value = body.get(key)
        return datetime.fromtimestamp(value, timezone.utc).isoformat() if isinstance(value, (int, float)) else None

    return {
        "url": url,
        "available": True,
        "last_run_initialisation_time_utc": as_utc("last_run_initialisation_time"),
        "last_run_availability_time_utc": as_utc("last_run_availability_time"),
        "last_run_modification_time_utc": as_utc("last_run_modification_time"),
        "update_interval_seconds": body.get("update_interval_seconds"),
        "temporal_resolution_seconds": body.get("temporal_resolution_seconds"),
    }


# ---------------------------------------------------------------- parsing and validation


def check_grid_cell(location: Location, body: Dict[str, Any]) -> Dict[str, Any]:
    lat, lon = body.get("latitude"), body.get("longitude")
    for name, value, limit in (("latitude", lat, 90), ("longitude", lon, 180)):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or abs(value) > limit:
            raise ForecastError(f"returned grid-cell {name} is not a valid coordinate: {value!r}")
    distance = round(distance_km(location.latitude, location.longitude, lat, lon), 2)
    if distance > MAX_GRID_DISTANCE_KM:
        raise ForecastError(f"grid cell is {distance} km from the requested point (limit {MAX_GRID_DISTANCE_KM} km)")
    return {
        "requested_latitude": location.latitude,
        "requested_longitude": location.longitude,
        "grid_cell_latitude": lat,
        "grid_cell_longitude": lon,
        "distance_requested_to_grid_cell_km": distance,
        "elevation_used_for_downscaling_m": body.get("elevation"),
        "cell_selection": CELL_SELECTION,
    }


def parse_forecast(
    body: Dict[str, Any], location: Location, retrieved_at_utc: datetime, model: str
) -> List[Dict[str, Any]]:
    """One forecast record per valid hour.

    Raises ForecastError for: API error body, non-UTC offset, missing hourly block or field,
    unexpected unit, arrays of different length, no hours, unparseable or duplicate
    timestamps, timestamps not one hour apart, invalid grid cell, or a variable that is null
    for every hour. Individual missing or invalid values are kept and flagged.
    """
    if retrieved_at_utc.tzinfo is None:
        raise ValueError("retrieved_at_utc must be timezone-aware")
    if body.get("error"):
        raise ForecastError(f"API error: {body.get('reason')}")
    if body.get("utc_offset_seconds") != 0:
        raise ForecastError(f"expected utc_offset_seconds 0, got {body.get('utc_offset_seconds')!r}")
    hourly, units = body.get("hourly"), body.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        raise ForecastError("response has no 'hourly' or 'hourly_units' object")
    for field, unit in EXPECTED_UNITS.items():
        if field not in hourly:
            raise ForecastError(f"missing hourly field {field!r}")
        if units.get(field) != unit:
            raise ForecastError(f"unit for {field!r} is {units.get(field)!r}, expected {unit!r}")
    lengths = {field: len(hourly[field]) for field in EXPECTED_UNITS}
    if len(set(lengths.values())) != 1:
        raise ForecastError(f"hourly arrays have different lengths: {lengths}")
    if lengths["time"] == 0:
        raise ForecastError("response contains no hours")
    for variable in HOURLY_VARIABLES:
        if all(v is None for v in hourly[variable]):
            raise ForecastError(f"all {lengths['time']} values of {variable!r} are null for model {model!r}")

    times = []
    for text in hourly["time"]:
        try:
            times.append(datetime.fromisoformat(text).replace(tzinfo=timezone.utc))
        except (TypeError, ValueError) as exc:
            raise ForecastError(f"cannot parse timestamp {text!r}") from exc
    if len(set(times)) != len(times):
        raise ForecastError("response contains duplicate timestamps")
    if any(b - a != timedelta(hours=1) for a, b in zip(times, times[1:])):
        raise ForecastError("timestamps are not consecutive hours")

    cell = check_grid_cell(location, body)
    records = []
    for i, valid_time in enumerate(times):
        temperature, humidity = hourly["temperature_2m"][i], hourly["relative_humidity_2m"][i]
        issues = check_values(temperature, humidity)
        records.append({
            "location_key": location.key,
            "source": SOURCE_NAME,
            "model": model,
            "data_type": DATA_TYPE,
            "valid_time_utc": valid_time,
            "retrieved_at_utc": retrieved_at_utc,
            "model_run_time_utc": None,
            "hours_after_retrieval": round((valid_time - retrieved_at_utc).total_seconds() / 3600, 2),
            "time_relation": time_relation(valid_time, retrieved_at_utc),
            "temperature_c": temperature,
            "relative_humidity_pct": humidity,
            "is_valid": not issues,
            "quality_issues": issues,
            "grid_cell_latitude": cell["grid_cell_latitude"],
            "grid_cell_longitude": cell["grid_cell_longitude"],
            "elevation_used_for_downscaling_m": cell["elevation_used_for_downscaling_m"],
        })
    return records


# ---------------------------------------------------------------- quality summary


def quality_summary(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    records = list(records)
    fields = ("temperature_c", "relative_humidity_pct")
    keys = [(r["location_key"], r["model"], r["valid_time_utc"]) for r in records]
    per_location: Dict[str, Dict[str, Any]] = {}
    for r in records:
        s = per_location.setdefault(r["location_key"], {"received": 0, "valid": 0, "missing_temperature": 0,
                                                       "missing_humidity": 0, "past": 0, "current": 0, "future": 0})
        s["received"] += 1
        s["valid"] += int(r["is_valid"])
        s["missing_temperature"] += int(r["temperature_c"] is None)
        s["missing_humidity"] += int(r["relative_humidity_pct"] is None)
        s[r["time_relation"]] += 1
    valid_times = [r["valid_time_utc"] for r in records]
    ahead = [r["hours_after_retrieval"] for r in records]
    return {
        "sources": sorted({r["source"] for r in records}),
        "data_types": sorted({r["data_type"] for r in records}),
        "models": sorted({r["model"] for r in records}),
        "records_received": len(records),
        "records_valid": sum(r["is_valid"] for r in records),
        "records_with_issues": sum(not r["is_valid"] for r in records),
        "missing_values": {f: sum(r[f] is None for r in records) for f in fields},
        "invalid_values": {
            f: sum(any(i.startswith(f"{f}:") and not i.endswith("missing") for i in r["quality_issues"]) for r in records)
            for f in fields
        },
        "duplicate_keys": len(keys) - len(set(keys)),
        "first_valid_time_utc": min(valid_times).isoformat() if valid_times else None,
        "last_valid_time_utc": max(valid_times).isoformat() if valid_times else None,
        "hours_after_retrieval_range": [min(ahead), max(ahead)] if ahead else None,
        "time_relation_counts": {k: sum(r["time_relation"] == k for r in records) for k in ("past", "current", "future")},
        "retrieved_at_utc": sorted({r["retrieved_at_utc"].isoformat() for r in records}),
        "model_run_time_utc_known": any(r["model_run_time_utc"] is not None for r in records),
        "records_per_location": per_location,
    }


# ---------------------------------------------------------------- saving


def _stamp(t: datetime) -> str:
    return t.strftime("%Y%m%dT%H%M%SZ")


def save_raw(
    output_dir: Path, location: Location, params: Dict[str, Any], result: Dict[str, Any], retrieved_at_utc: datetime,
    run_id: str, model_metadata: Dict[str, Any], purpose: str,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"open_meteo_forecast_{params['models']}_{location.key}_{_stamp(retrieved_at_utc)}.json"
    metadata = {
        "source": SOURCE_NAME,
        "data_type": DATA_TYPE,
        "model": params["models"],
        "purpose": purpose,
        "run_id": run_id,
        "endpoint": BASE_URL,
        "request_url": result["url"],
        "request_params": params,
        "http_status": result["status_code"],
        "retrieved_at_utc": retrieved_at_utc.isoformat(),
        "model_run_time_utc": None,
        "model_run_time_note": ("Not reported by the Forecast API. 'model_metadata' is the latest run the "
                                "server reported for this model around the request; it is context only and "
                                "is not proven to be the run behind every value (forecasts are stitched)."),
        "model_metadata": model_metadata,
        "location_key": location.key,
        "location_name": location.name,
        "location_coordinate_source": (
            f"{location.source} {location.source_id}, {location.source_feature_type}, accessed {location.accessed}"),
        "grid_cell": check_grid_cell(location, result["body"]),
        "value_meaning": "modeled forecast values for a weather-model grid cell, not station measurements",
        "note": "The 'response' object is the API body exactly as returned.",
    }
    path.write_text(json.dumps({"metadata": metadata, "response": result["body"]}, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return path


# ---------------------------------------------------------------- one collection run


def collect(
    site_keys: List[str],
    model: str = DEFAULT_MODEL,
    forecast_hours: int = DEFAULT_FORECAST_HOURS,
    raw_dir: Path = Path("data/raw/open_meteo_forecast"),
    state_dir: Optional[Path] = Path("data/state"),
    session: Optional[requests.Session] = None,
    purpose: str = "forecast collection",
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Run one collection for several sites. Returns the run report (also used by the CLI)."""
    started = now or datetime.now(timezone.utc)
    run_id = f"forecast-{model}-{_stamp(started)}"
    own_session = session is None
    http = session or requests.Session()
    records: List[Dict[str, Any]] = []
    raw_files: Dict[str, str] = {}
    sites: Dict[str, Any] = {}
    failures: Dict[str, str] = {}
    try:
        meta_before = fetch_model_metadata(model, session=http)
        for key in site_keys:
            location = LOCATIONS[key]
            params = build_params(location, model, forecast_hours)
            try:
                result = fetch_json(BASE_URL, params, session=http)
                retrieved_at = now or datetime.now(timezone.utc)
                site_records = parse_forecast(result["body"], location, retrieved_at, model)
                if len(site_records) != forecast_hours:
                    raise ForecastError(f"expected {forecast_hours} hours, received {len(site_records)}")
            except (ApiRequestError, ForecastError) as exc:
                log.error("[%s] %s", key, exc)
                failures[key] = str(exc)
                continue
            meta_after = fetch_model_metadata(model, session=http)
            model_metadata = {"before_request": meta_before, "after_request": meta_after}
            path = save_raw(raw_dir, location, params, result, retrieved_at, run_id, model_metadata, purpose)
            raw_files[key] = path.as_posix()  # forward slashes: portable to Linux/Docker and the database
            sites[key] = {
                "raw_file": path.as_posix(),
                "retrieved_at_utc": retrieved_at.isoformat(),
                "hours": len(site_records),
                "valid": sum(r["is_valid"] for r in site_records),
                "first_valid_time_utc": site_records[0]["valid_time_utc"].isoformat(),
                "last_valid_time_utc": site_records[-1]["valid_time_utc"].isoformat(),
                # True when the window starts at the retrieval hour (expected with forecast_hours)
                "window_starts_at_retrieval_hour": site_records[0]["valid_time_utc"]
                == retrieved_at.replace(minute=0, second=0, microsecond=0),
                "grid_cell": check_grid_cell(location, result["body"]),
                "latest_run_reported_by_server_utc": meta_after.get("last_run_initialisation_time_utc"),
            }
            log.info("[%s] %d hours, grid cell %s, %s", key, len(site_records),
                     (sites[key]["grid_cell"]["grid_cell_latitude"], sites[key]["grid_cell"]["grid_cell_longitude"]),
                     path)
            records.extend(site_records)
    finally:
        if own_session:
            http.close()

    report: Dict[str, Any] = {
        "run_id": run_id,
        "purpose": purpose,
        "source": SOURCE_NAME,
        "data_type": DATA_TYPE,
        "model": model,
        "forecast_hours": forecast_hours,
        "quality_summary": quality_summary(records),
        "snapshot_fingerprint": snapshot_fingerprint(records),
        "sites": sites,
        "failures": failures,
    }
    if state_dir is not None and records:
        tracking = RevisionStore(state_dir).apply(records, run_id, max(r["retrieved_at_utc"] for r in records), raw_files)
        report["change_tracking"] = {k: v for k, v in tracking.items() if k not in ("raw_files",)}
    report["_records"] = records
    return report


def save_report(report: Dict[str, Any], report_dir: Path) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"{report['run_id']}_quality_report.json"
    content = {k: v for k, v in report.items() if not k.startswith("_")}
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path


# ---------------------------------------------------------------- command line


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Collect hourly forecasts from the Open-Meteo Forecast API.")
    parser.add_argument("--site", required=True, nargs="+", choices=sorted(LOCATIONS) + ["all"])
    parser.add_argument("--model", default=DEFAULT_MODEL, choices=SUPPORTED_MODELS)
    parser.add_argument("--forecast-hours", type=int, default=DEFAULT_FORECAST_HOURS,
                        help=f"hourly steps from the current UTC hour (1-{MAX_FORECAST_HOURS}, default {DEFAULT_FORECAST_HOURS})")
    parser.add_argument("--out", type=Path, default=Path("data/raw/open_meteo_forecast"), help="raw response folder")
    parser.add_argument("--state-dir", type=Path, default=Path("data/state"), help="revision store folder")
    parser.add_argument("--no-tracking", action="store_true", help="do not update the revision store")
    parser.add_argument("--report-dir", type=Path, default=None, help="quality report folder (default: --out)")
    parser.add_argument("--purpose", default="forecast collection")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)sZ %(levelname)s %(name)s: %(message)s")
    logging.Formatter.converter = time.gmtime  # log times in UTC, like the data

    keys = sorted(LOCATIONS) if "all" in args.site else list(dict.fromkeys(args.site))
    try:
        report = collect(keys, args.model, args.forecast_hours, args.out,
                         None if args.no_tracking else args.state_dir, purpose=args.purpose)
    except ValueError as exc:
        parser.error(str(exc))
    path = save_report(report, args.report_dir or args.out)
    log.info("quality report: %s", path)
    summary = {"quality_summary": report["quality_summary"], "change_tracking": report.get("change_tracking", {})}
    summary["change_tracking"].pop("changes", None)
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
