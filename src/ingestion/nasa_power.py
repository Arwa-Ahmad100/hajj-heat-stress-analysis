"""Collector for the NASA POWER Hourly API (MERRA-2 based meteorology).

Status: TESTED (tests/test_nasa_power.py, offline). Live collection of Hajj seasons 1444-1446
checked on 2026-12-01 (docs/nasa_power.md).

Endpoint: https://power.larc.nasa.gov/api/temporal/hourly/point
Parameters used: T2M (Temperature at 2 Meters, C) and RH2M (Relative Humidity at 2 Meters, %),
community=RE, format=JSON, time-standard=UTC.

Time standard (important):
    The Hourly API DEFAULTS to Local Solar Time (LST), a longitude-based "solar" time that
    may differ from the official time zone. This collector always sends time-standard=UTC
    and rejects any response whose header does not say "UTC". Keys look like "YYYYMMDDHH".
    Live check 2026-12-01: for these sites, LST values equal UTC values shifted by +3 h.

Missing data:
    NASA POWER marks missing values with the fill value in header.fill_value (-999.0, checked
    live). Fill values become None and are flagged; they are never interpolated or replaced.
    A variable that is fill for every hour makes the response a failure.

Grid:
    The data are at native source resolution: MERRA-2, 0.5 deg latitude x 0.625 deg longitude
    (POWER docs). The response does not report the grid cell. merra2_cell() gives the nearest
    cell centre on the regular MERRA-2 grid (lat = -90 + 0.5 j, lon = -180 + 0.625 i); this
    is an inference, consistent with a live test where all three sites returned identical
    values and points outside that cell did not. geometry[2] is the elevation the API reports
    (592.96 m for all three sites), which differs from the sites' own elevation.

Run from the repository root:
    .venv\\Scripts\\python.exe -m src.ingestion.nasa_power --site all --season 1446
"""

import argparse
import csv
import json
import logging
import math
import statistics
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from src.ingestion import hajj_seasons
from src.ingestion.http_client import ApiRequestError, fetch_json
from src.ingestion.locations import LOCATIONS, Location
from src.ingestion.open_meteo_historical import check_values, distance_km

BASE_URL = "https://power.larc.nasa.gov/api/temporal/hourly/point"
SOURCE_NAME = "nasa-power"
PRODUCT = "merra2"  # header.sources = ["MERRA2", "POWER"] in the live response
DATA_TYPE = "historical"
PARAMETERS = ("T2M", "RH2M")
EXPECTED_UNITS = {"T2M": "C", "RH2M": "%"}
COMMUNITY = "RE"
TIME_STANDARD = "UTC"
MERRA2_LAT_STEP = 0.5
MERRA2_LON_STEP = 0.625
# "POWER's Reference" wording from https://power.larc.nasa.gov/docs/referencing/ (read 2026-12-01)
CITATION = (
    "The data was obtained from National Aeronautics and Space Administration (NASA) Langley Research "
    "Center's Prediction Of Worldwide Energy Resources (POWER) project funded through the NASA Earth "
    "Science Division."
)
DATA_REFERENCE_TEMPLATE = "The data was obtained from the POWER Project's Hourly {version} version on {date}."

log = logging.getLogger(__name__)


class PowerError(Exception):
    """The response is not usable NASA POWER data."""


# ---------------------------------------------------------------- request


def build_params(location: Location, start_date: date, end_date: date) -> Dict[str, Any]:
    if end_date < start_date:
        raise ValueError(f"end_date {end_date} is before start_date {start_date}")
    return {
        "parameters": ",".join(PARAMETERS),
        "community": COMMUNITY,
        "latitude": location.latitude,
        "longitude": location.longitude,
        "start": start_date.strftime("%Y%m%d"),
        "end": end_date.strftime("%Y%m%d"),
        "format": "JSON",
        "time-standard": TIME_STANDARD,
    }


def detect_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """json.loads hook: keeps the first value and records keys that appear more than once."""
    result: Dict[str, Any] = {}
    duplicates: List[str] = []
    for key, value in pairs:
        if key in result:
            duplicates.append(key)
            continue
        result[key] = value
    if duplicates:
        result["__duplicate_keys__"] = duplicates
    return result


# ---------------------------------------------------------------- grid


def merra2_cell(latitude: float, longitude: float) -> Tuple[float, float]:
    """Nearest MERRA-2 grid-cell centre (inferred; the API does not report it)."""
    lat = round(round(latitude / MERRA2_LAT_STEP) * MERRA2_LAT_STEP, 6)
    lon = round(round((longitude + 180) / MERRA2_LON_STEP) * MERRA2_LON_STEP - 180, 6)
    return lat, lon


def grid_info(location: Location, body: Dict[str, Any]) -> Dict[str, Any]:
    lat, lon = merra2_cell(location.latitude, location.longitude)
    coords = (body.get("geometry") or {}).get("coordinates") or []
    return {
        "requested_latitude": location.latitude,
        "requested_longitude": location.longitude,
        "returned_point": coords[:2] if len(coords) >= 2 else None,
        "elevation_reported_m": coords[2] if len(coords) >= 3 else None,
        "grid_cell_latitude": lat,
        "grid_cell_longitude": lon,
        "grid_cell_inferred": True,
        "grid_resolution": "0.5 deg latitude x 0.625 deg longitude (MERRA-2)",
        "distance_requested_to_grid_cell_km": round(distance_km(location.latitude, location.longitude, lat, lon), 2),
    }


# ---------------------------------------------------------------- parsing and validation


def parse_timestamp(key: str) -> datetime:
    if len(key) != 10 or not key.isdigit():
        raise PowerError(f"timestamp key {key!r} is not YYYYMMDDHH")
    try:
        return datetime.strptime(key, "%Y%m%d%H").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise PowerError(f"timestamp key {key!r} is not a valid date and hour") from exc


def parse_power(body: Dict[str, Any], location: Location, retrieved_at_utc: datetime) -> List[Dict[str, Any]]:
    """One record per UTC hour.

    Raises PowerError for: error messages instead of data, a time standard other than UTC,
    unexpected units, missing parameters, duplicate or malformed timestamps, different
    timestamp sets per parameter, no hours, non-consecutive hours, or a parameter that is
    the fill value for every hour. Single fill values and invalid humidity are kept and flagged.
    """
    if retrieved_at_utc.tzinfo is None:
        raise ValueError("retrieved_at_utc must be timezone-aware")
    header = body.get("header")
    if not isinstance(header, dict) or "properties" not in body:
        raise PowerError(f"no data in response: {body.get('messages') or body.get('header')}")
    if header.get("time_standard") != TIME_STANDARD:
        raise PowerError(f"time_standard is {header.get('time_standard')!r}, expected {TIME_STANDARD!r}")
    fill = header.get("fill_value")
    if not isinstance(fill, (int, float)):
        raise PowerError("header has no numeric fill_value")

    meta = body.get("parameters") or {}
    data = (body.get("properties") or {}).get("parameter") or {}
    for code, unit in EXPECTED_UNITS.items():
        if code not in data:
            raise PowerError(f"parameter {code} missing from response")
        if (meta.get(code) or {}).get("units") != unit:
            raise PowerError(f"unit for {code} is {(meta.get(code) or {}).get('units')!r}, expected {unit!r}")
        if "__duplicate_keys__" in data[code]:
            raise PowerError(f"duplicate timestamps in {code}: {data[code]['__duplicate_keys__'][:5]}")

    keys_t, keys_rh = list(data["T2M"]), list(data["RH2M"])
    if set(keys_t) != set(keys_rh):
        raise PowerError("T2M and RH2M have different timestamps")
    if not keys_t:
        raise PowerError("response contains no hours")
    for code in PARAMETERS:
        if all(v == fill or v is None for v in data[code].values()):
            raise PowerError(f"all {len(keys_t)} values of {code} are the fill value {fill}; no data for this period")

    times = sorted((parse_timestamp(k), k) for k in keys_t)
    if any(b[0] - a[0] != timedelta(hours=1) for a, b in zip(times, times[1:])):
        raise PowerError("timestamps are not consecutive hours")

    cell = grid_info(location, body)
    records = []
    for ts, key in times:
        raw_t, raw_rh = data["T2M"][key], data["RH2M"][key]
        issues = []
        t = None if raw_t == fill else raw_t
        rh = None if raw_rh == fill else raw_rh
        if raw_t == fill:
            issues.append(f"temperature_c: fill value {fill}")
        if raw_rh == fill:
            issues.append(f"relative_humidity_pct: fill value {fill}")
        issues += [i for i in check_values(t, rh) if not i.endswith("missing")]
        if t is None and raw_t != fill:
            issues.append("temperature_c: missing")
        if rh is None and raw_rh != fill:
            issues.append("relative_humidity_pct: missing")
        records.append({
            "location_key": location.key,
            "source": SOURCE_NAME,
            "model": PRODUCT,
            "data_type": DATA_TYPE,
            "timestamp_utc": ts,
            "temperature_c": t,
            "relative_humidity_pct": rh,
            "is_valid": not issues,
            "quality_issues": issues,
            "grid_cell_latitude": cell["grid_cell_latitude"],
            "grid_cell_longitude": cell["grid_cell_longitude"],
            "elevation_reported_m": cell["elevation_reported_m"],
            "retrieved_at_utc": retrieved_at_utc,
        })
    return records


# ---------------------------------------------------------------- quality summary


def quality_summary(records: List[Dict[str, Any]], expected_hours: Optional[int] = None) -> Dict[str, Any]:
    fields = ("temperature_c", "relative_humidity_pct")
    per_location: Dict[str, Dict[str, int]] = {}
    for r in records:
        s = per_location.setdefault(r["location_key"], {"received": 0, "valid": 0})
        s["received"] += 1
        s["valid"] += int(r["is_valid"])
    keys = [(r["location_key"], r["model"], r["timestamp_utc"]) for r in records]
    times = [r["timestamp_utc"] for r in records]
    return {
        "sources": sorted({r["source"] for r in records}),
        "models": sorted({r["model"] for r in records}),
        "records_received": len(records),
        "records_valid": sum(r["is_valid"] for r in records),
        "records_with_issues": sum(not r["is_valid"] for r in records),
        "fill_values": {f: sum(any(i.startswith(f"{f}: fill") for i in r["quality_issues"]) for r in records)
                        for f in fields},
        "missing_values": {f: sum(r[f] is None for r in records) for f in fields},
        "invalid_values": {f: sum(any(i.startswith(f"{f}:") and ("outside" in i or "not a finite" in i)
                                      for i in r["quality_issues"]) for r in records) for f in fields},
        "duplicate_keys": len(keys) - len(set(keys)),
        "expected_hours_per_location": expected_hours,
        "first_timestamp_utc": min(times).isoformat() if times else None,
        "last_timestamp_utc": max(times).isoformat() if times else None,
        "retrieved_at_utc": sorted({r["retrieved_at_utc"].isoformat() for r in records}),
        "records_per_location": per_location,
    }


def describe(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    valid = [r for r in records if r["is_valid"]]

    def stats(field):
        values = [r[field] for r in valid]
        if not values:
            return {"min": None, "mean": None, "max": None}
        return {"min": min(values), "mean": round(statistics.fmean(values), 2), "max": max(values)}

    return {"valid_hours": len(valid), "temperature_c": stats("temperature_c"),
            "relative_humidity_pct": stats("relative_humidity_pct")}


def identical_series(by_site: Dict[str, List[Dict[str, Any]]]) -> List[List[str]]:
    """Groups of sites whose value series are exactly identical (same source grid cell)."""
    groups: Dict[tuple, List[str]] = {}
    for site, recs in by_site.items():
        signature = tuple((r["timestamp_utc"], r["temperature_c"], r["relative_humidity_pct"]) for r in recs)
        groups.setdefault(signature, []).append(site)
    return [sorted(v) for v in groups.values() if len(v) > 1]


# ---------------------------------------------------------------- saving


def save_raw(output_dir: Path, location: Location, params: Dict[str, Any], result: Dict[str, Any],
             retrieved_at_utc: datetime, purpose: str, extra: Optional[Dict[str, Any]] = None) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"nasa_power_{location.key}_{params['start']}_{params['end']}_utc.json"
    header = result["body"].get("header", {})
    version = (header.get("api") or {}).get("version")
    metadata = {
        "source": SOURCE_NAME,
        "product": PRODUCT,
        "data_type": DATA_TYPE,
        "purpose": purpose,
        "endpoint": BASE_URL,
        "request_url": result["url"],
        "request_params": params,
        "http_status": result["status_code"],
        "retrieved_at_utc": retrieved_at_utc.isoformat(),
        "api_version": version,
        "header_sources": header.get("sources"),
        "time_standard": header.get("time_standard"),
        "fill_value": header.get("fill_value"),
        "location_key": location.key,
        "location_coordinate_source": (
            f"{location.source} {location.source_id}, {location.source_feature_type}, accessed {location.accessed}"),
        "grid": grid_info(location, result["body"]),
        "value_meaning": "MERRA-2 based modeled values for a ~50 km grid cell, not station measurements",
        "attribution": CITATION,
        "data_reference": DATA_REFERENCE_TEMPLATE.format(version=version, date=retrieved_at_utc.strftime("%Y/%m/%d")),
        "note": "The 'response' object is the API body exactly as returned.",
    }
    metadata.update(extra or {})
    path.write_text(json.dumps({"metadata": metadata, "response": result["body"]}, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return path


CSV_COLUMNS = ["hajj_season", "dhu_al_hijjah_day", "location_key", "source", "model", "data_type",
               "timestamp_utc", "timestamp_riyadh", "temperature_c", "relative_humidity_pct", "is_valid",
               "quality_issues", "grid_cell_latitude", "grid_cell_longitude", "elevation_reported_m",
               "retrieved_at_utc"]


def write_season_csv(path: Path, records: List[Dict[str, Any]], season: hajj_seasons.HajjSeason) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for r in records:
            local = r["timestamp_utc"].astimezone(hajj_seasons.LOCAL_TZ)
            writer.writerow({
                "hajj_season": season.key,
                "dhu_al_hijjah_day": hajj_seasons.dhu_al_hijjah_day(season, local.date()),
                **{k: r[k] for k in ("location_key", "source", "model", "data_type", "temperature_c",
                                     "relative_humidity_pct", "is_valid", "grid_cell_latitude",
                                     "grid_cell_longitude", "elevation_reported_m")},
                "timestamp_utc": r["timestamp_utc"].isoformat(),
                "timestamp_riyadh": local.isoformat(),
                "quality_issues": "; ".join(r["quality_issues"]),
                "retrieved_at_utc": r["retrieved_at_utc"].isoformat(),
            })
    return path


# ---------------------------------------------------------------- collection


def collect_season(season: hajj_seasons.HajjSeason, site_keys: List[str], raw_dir: Path,
                   session: Optional[requests.Session] = None, pause_seconds: float = 0.5,
                   sleep=time.sleep) -> Dict[str, Any]:
    start_utc, end_utc = hajj_seasons.season_window_utc(season)
    api_start, api_end = hajj_seasons.api_date_range(start_utc, end_utc)
    expected = hajj_seasons.expected_hours(start_utc, end_utc)
    window = {
        "key": season.key, "local_timezone": hajj_seasons.LOCAL_TIMEZONE_NAME,
        "local_start": season.local_start.isoformat(), "local_end_inclusive": season.local_end.isoformat(),
        "window_start_utc": start_utc.isoformat(), "window_end_utc_exclusive": end_utc.isoformat(),
        "expected_hours": expected, "date_source": season.announcement_source,
    }
    own = session is None
    http = session or requests.Session()
    kept: List[Dict[str, Any]] = []
    by_site: Dict[str, List[Dict[str, Any]]] = {}
    sites: Dict[str, Any] = {}
    failures: Dict[str, str] = {}
    try:
        for i, key in enumerate(site_keys):
            if i:
                sleep(pause_seconds)  # be gentle with a public service without a stated rate limit
            location = LOCATIONS[key]
            params = build_params(location, api_start, api_end)
            try:
                result = fetch_json(BASE_URL, params, session=http, timeout=90,
                                    object_pairs_hook=detect_duplicate_keys)
                retrieved = datetime.now(timezone.utc)
                records = parse_power(result["body"], location, retrieved)
            except (ApiRequestError, PowerError) as exc:
                log.error("[%s] %s", key, exc)
                failures[key] = str(exc)
                continue
            in_window = [r for r in records if start_utc <= r["timestamp_utc"] < end_utc]
            present = {r["timestamp_utc"] for r in in_window}
            gaps = [start_utc + timedelta(hours=h) for h in range(expected)
                    if start_utc + timedelta(hours=h) not in present]
            path = save_raw(raw_dir, location, params, result, retrieved,
                            purpose=f"Hajj season {season.key} AH collection", extra={"hajj_season": window})
            sites[key] = {
                "raw_file": str(path), "hours_returned_by_api": len(records), "hours_in_season_window": len(in_window),
                "expected_hours": expected, "complete": not gaps, "missing_hours_utc": [g.isoformat() for g in gaps],
                "grid": grid_info(location, result["body"]), "statistics": describe(in_window),
            }
            log.info("[%s] %d/%d hours in window", key, len(in_window), expected)
            by_site[key] = in_window
            kept.extend(in_window)
    finally:
        if own:
            http.close()
    return {"season": window, "records": kept, "sites": sites, "failures": failures,
            "sites_with_identical_series": identical_series(by_site)}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Collect NASA POWER hourly T2M and RH2M for a Hajj season.")
    parser.add_argument("--site", required=True, nargs="+", choices=sorted(LOCATIONS) + ["all"])
    parser.add_argument("--season", required=True, choices=sorted(hajj_seasons.SEASONS))
    parser.add_argument("--out", type=Path, default=Path("data/raw/nasa_power"))
    parser.add_argument("--report-dir", type=Path, default=None)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)sZ %(levelname)s %(name)s: %(message)s")
    logging.Formatter.converter = time.gmtime

    keys = sorted(LOCATIONS) if "all" in args.site else list(dict.fromkeys(args.site))
    season = hajj_seasons.SEASONS[args.season]
    run = collect_season(season, keys, args.out)
    if not run["records"]:
        print(json.dumps(run["failures"], indent=2))
        return 1
    csv_path = write_season_csv(args.out / f"hajj_{season.key}_nasa_power_hourly.csv", run["records"], season)
    report = {
        "purpose": f"Hajj season {season.key} AH collection from NASA POWER",
        "source": SOURCE_NAME, "product": PRODUCT, "season": run["season"],
        "quality_summary": quality_summary(run["records"], run["season"]["expected_hours"]),
        "sites": {k: {kk: vv for kk, vv in v.items() if kk != "raw_file"} for k, v in run["sites"].items()},
        "sites_with_identical_series": run["sites_with_identical_series"],
        "failures": run["failures"],
        "attribution": CITATION,
        "hourly_csv_local_only": str(csv_path),
    }
    report_dir = args.report_dir or args.out
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"hajj_{season.key}_nasa_power_quality_report.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log.info("quality report: %s", path)
    print(json.dumps(report["quality_summary"], indent=2, default=str))
    incomplete = [k for k, v in run["sites"].items() if not v["complete"]]
    return 1 if run["failures"] or incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
