"""Collector for the Open-Meteo Historical Weather API.

Status: TESTED (tests/test_open_meteo_historical.py, offline: local fixtures and a fake
HTTP session). Live requests checked on 2026-12-01 (docs/data_sources.md).

What it does, for each requested site:
    1. Builds the request: hourly temperature_2m and relative_humidity_2m, timestamps in
       GMT (UTC), and the documented defaults written out explicitly
       (models=best_match, cell_selection=land) so the request is reproducible.
    2. Calls the API with a timeout. Retries only on network errors, HTTP 429, and HTTP 5xx.
       Other 4xx errors are not retried, because they mean the request itself is wrong.
    3. Parses the response into one record per hour. Every record keeps the source, units,
       retrieval time, and the grid cell that produced it. Missing values stay None and
       invalid values are flagged, never filled or dropped.
    4. Saves the raw response unchanged, with provenance metadata, and a data quality summary.

Important: values are modeled values for a weather-model grid cell. They are not
measurements from a weather station at the site.

Run from the repository root:
    .venv\\Scripts\\python.exe -m src.ingestion.open_meteo_historical --site all --start 2024-06-01 --end 2024-06-02
"""

import argparse
import json
import math
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

import requests

from src.ingestion.locations import LOCATIONS, Location

BASE_URL = "https://archive-api.open-meteo.com/v1/archive"
SOURCE_NAME = "open-meteo-historical"
HOURLY_VARIABLES = ("temperature_2m", "relative_humidity_2m")
# Units confirmed in live responses of 2026-12-01 (hourly_units).
EXPECTED_UNITS = {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%"}
# Documented defaults, sent explicitly so that a saved request can be replayed exactly.
MODEL_SELECTION = "best_match"
CELL_SELECTION = "land"

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
EARTH_RADIUS_KM = 6371.0088


class OpenMeteoError(Exception):
    """Raised when the API call fails or the response does not have the expected shape."""


# ---------------------------------------------------------------- request


def build_params(location: Location, start_date: date, end_date: date) -> Dict[str, Any]:
    if end_date < start_date:
        raise ValueError(f"end_date {end_date} is before start_date {start_date}")
    return {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "GMT",
        "models": MODEL_SELECTION,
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


def grid_cell_info(location: Location, body: Dict[str, Any]) -> Dict[str, Any]:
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
        "model_selection": MODEL_SELECTION,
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


def parse_hourly(body: Dict[str, Any], location: Location, retrieved_at_utc: datetime) -> List[Dict[str, Any]]:
    """Turn the API JSON into one record per hour.

    Structural checks (raise OpenMeteoError): not an error body, UTC offset is 0, units
    match EXPECTED_UNITS, all hourly arrays have the same length, timestamps parse.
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

    cell = grid_cell_info(location, body)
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


# ---------------------------------------------------------------- quality summary


def quality_summary(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Counts for the data quality report. Works on records from one or several sites."""
    records = list(records)
    fields = ("temperature_c", "relative_humidity_pct")
    missing = {f: sum(1 for r in records if r[f] is None) for f in fields}
    invalid = {
        f: sum(1 for r in records if any(i.startswith(f"{f}:") and not i.endswith("missing") for i in r["quality_issues"]))
        for f in fields
    }
    per_location: Dict[str, Dict[str, int]] = {}
    seen = set()
    duplicates = 0
    for r in records:
        stats = per_location.setdefault(r["location_key"], {"received": 0, "valid": 0})
        stats["received"] += 1
        stats["valid"] += int(r["is_valid"])
        key = (r["location_key"], r["timestamp_utc"])
        duplicates += key in seen
        seen.add(key)
    timestamps = [r["timestamp_utc"] for r in records]
    retrieved = sorted({r["retrieved_at_utc"] for r in records})
    return {
        "sources": sorted({r["source"] for r in records}),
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
    }


# ---------------------------------------------------------------- saving


def save_raw(
    output_dir: Path,
    location: Location,
    params: Dict[str, Any],
    result: Dict[str, Any],
    retrieved_at_utc: datetime,
    purpose: str,
) -> Path:
    """Save the raw response unchanged, inside an envelope that records provenance."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"open_meteo_historical_{location.key}_{params['start_date']}_{params['end_date']}.json"
    envelope = {
        "metadata": {
            "source": SOURCE_NAME,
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
            "grid_cell": grid_cell_info(location, result["body"]),
            "value_meaning": "modeled values for a weather-model grid cell, not station measurements",
            "note": "The 'response' object is the API body exactly as returned.",
        },
        "response": result["body"],
    }
    path.write_text(json.dumps(envelope, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def save_summary(output_dir: Path, summary: Dict[str, Any], params: Dict[str, Any], purpose: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"open_meteo_historical_quality_summary_{params['start_date']}_{params['end_date']}.json"
    path.write_text(json.dumps({"purpose": purpose, **summary}, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


# ---------------------------------------------------------------- command line


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch hourly historical weather from Open-Meteo.")
    parser.add_argument("--site", required=True, nargs="+", choices=sorted(LOCATIONS) + ["all"])
    parser.add_argument("--start", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--out", default="data/raw", type=Path, help="output folder (default: data/raw)")
    parser.add_argument("--purpose", default="historical collection", help="free text stored in the metadata")
    args = parser.parse_args(argv)

    keys = sorted(LOCATIONS) if "all" in args.site else list(dict.fromkeys(args.site))
    all_records: List[Dict[str, Any]] = []
    params: Dict[str, Any] = {}
    failures = 0
    with requests.Session() as session:
        for key in keys:
            location = LOCATIONS[key]
            params = build_params(location, args.start, args.end)
            retrieved_at = datetime.now(timezone.utc)
            try:
                result = fetch(params, session=session)
                records = parse_hourly(result["body"], location, retrieved_at)
            except OpenMeteoError as exc:
                print(f"ERROR [{key}]: {exc}")
                failures += 1
                continue
            path = save_raw(args.out, location, params, result, retrieved_at, args.purpose)
            cell = grid_cell_info(location, result["body"])
            print(
                f"[{key}] saved {path} | records {len(records)} | grid cell "
                f"{cell['grid_cell_latitude']}, {cell['grid_cell_longitude']} "
                f"({cell['distance_requested_to_grid_cell_km']} km from requested point)"
            )
            all_records.extend(records)

    if all_records:
        summary = quality_summary(all_records)
        path = save_summary(args.out, summary, params, args.purpose)
        print(f"quality summary saved: {path}")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
