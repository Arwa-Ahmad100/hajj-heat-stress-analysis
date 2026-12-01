"""Cross-source comparison: NASA POWER (MERRA-2) versus Open-Meteo ERA5-Land, per site and UTC hour.

Status: TESTED (tests/test_cross_source_comparison.py, offline). Run on real Hajj-season
data on 2026-12-01 (docs/nasa_power.md, section 6).

Method:
    - Main comparison: pair records by (location_key, timestamp_utc) exactly as each source
      publishes them. Both inputs must be UTC. No timestamp is changed.
    - Only pairs where both records are valid are used for statistics.
    - Differences are NASA POWER minus ERA5-Land. The two series are never averaged together.
    - Statistics per variable: mean of each source, mean bias (mean difference), MAE, RMSE,
      maximum absolute difference.
    - Shift sensitivity: the same statistics with ERA5-Land at UTC hour t paired with the
      POWER value published for hour t + k, for k = -1, 0, +1. k = 0 is the main comparison.
      Which shift gives the smallest error is NOT evidence of which time convention is
      correct (docs/nasa_power.md, section 6.3).
    - Reference scale for temperature: 3.32 degC, the hourly temperature RMSE that NASA POWER
      publishes for MERRA-2 against 2,599 NCEI ISD stations, 2001-2020
      (https://power.larc.nasa.gov/docs/methodology/data/sources_meteorology/). It is a summary
      statistic of typical model-station error, not a quality limit for single records. Hours
      with |dT| above it are only counted, for context.
    - For humidity no published reference scale is used; the 95th percentile of |dRH| is reported.
    - Neither product is treated as truth. Without an independent station reference, the
      comparison shows agreement between products, not accuracy.

Run from the repository root (needs the local season CSVs in data/raw/):
    .venv\\Scripts\\python.exe -m src.processing.cross_source_comparison
"""

import csv
import json
import math
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.ingestion import hajj_seasons

REFERENCE_RMSE_T_C = 3.32  # NASA POWER published hourly T2M RMSE vs ISD stations (2001-2020)
SHIFTS = (-1, 0, 1)
SOURCE_A = "nasa-power"
SOURCE_B = "open-meteo-historical"
FIELDS = ("temperature_c", "relative_humidity_pct")


def load_csv(path: Path) -> List[Dict[str, Any]]:
    """Read a season CSV written by either collector into comparable records."""
    rows = []
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "location_key": r["location_key"],
                "source": r["source"],
                "model": r["model"],
                "timestamp_utc": datetime.fromisoformat(r["timestamp_utc"]),
                "temperature_c": float(r["temperature_c"]) if r["temperature_c"] not in ("", "None") else None,
                "relative_humidity_pct": (float(r["relative_humidity_pct"])
                                          if r["relative_humidity_pct"] not in ("", "None") else None),
                "is_valid": r["is_valid"] == "True",
                "grid_cell": (r["grid_cell_latitude"], r["grid_cell_longitude"]),
            })
    return rows


def _index(records: List[Dict[str, Any]]) -> Dict[Tuple[str, datetime], Dict[str, Any]]:
    index = {}
    for r in records:
        if r["timestamp_utc"].utcoffset() != timedelta(0):
            raise ValueError(f"timestamp is not UTC: {r['timestamp_utc']}")
        key = (r["location_key"], r["timestamp_utc"])
        if key in index:
            raise ValueError(f"duplicate record for {key}")
        index[key] = r
    return index


def _percentile(values: List[float], q: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo), 2)


def _mean(values: List[float]) -> Optional[float]:
    return round(statistics.fmean(values), 2) if values else None


def error_stats(diffs: List[float]) -> Dict[str, Optional[float]]:
    """Mean bias, MAE, RMSE, and max |d| of a list of differences (POWER minus ERA5-Land)."""
    if not diffs:
        return {"n": 0, "mean_bias": None, "mae": None, "rmse": None, "max_abs": None}
    return {
        "n": len(diffs),
        "mean_bias": round(statistics.fmean(diffs), 2),
        "mae": round(statistics.fmean(abs(d) for d in diffs), 2),
        "rmse": round(math.sqrt(statistics.fmean(d * d for d in diffs)), 2),
        "max_abs": round(max(abs(d) for d in diffs), 2),
    }


def _diffs(p: Dict[datetime, Dict], e: Dict[datetime, Dict], field: str, shift_hours: int) -> List[float]:
    """ERA5-Land at UTC hour t paired with the POWER value published for t + shift_hours."""
    out = []
    for t, era in sorted(e.items()):
        pw = p.get(t + timedelta(hours=shift_hours))
        if pw is not None and pw["is_valid"] and era["is_valid"]:
            out.append(pw[field] - era[field])
    return out


def compare_site(power: List[Dict[str, Any]], era5: List[Dict[str, Any]], site: str) -> Dict[str, Any]:
    p = {k[1]: v for k, v in _index(power).items() if k[0] == site}
    e = {k[1]: v for k, v in _index(era5).items() if k[0] == site}
    matched = sorted(set(p) & set(e))
    pairs = [(p[t], e[t]) for t in matched if p[t]["is_valid"] and e[t]["is_valid"]]

    result: Dict[str, Any] = {
        "records": {SOURCE_A: len(p), SOURCE_B: len(e)},
        "matched_hours": len(matched),
        "valid_pairs": len(pairs),
        "unmatched_hours_utc": {
            f"only_{SOURCE_A}": [t.isoformat() for t in sorted(set(p) - set(e))],
            f"only_{SOURCE_B}": [t.isoformat() for t in sorted(set(e) - set(p))],
        },
        "pairs_excluded_as_invalid": len(matched) - len(pairs),
    }
    for field in FIELDS:
        diffs = [a[field] - b[field] for a, b in pairs]
        worst = max(pairs, key=lambda ab: abs(ab[0][field] - ab[1][field]), default=None)
        block = {
            "mean_nasa_power": _mean([a[field] for a, _ in pairs]),
            "mean_era5_land": _mean([b[field] for _, b in pairs]),
            **error_stats(diffs),
            "max_abs_at_utc": worst[0]["timestamp_utc"].isoformat() if worst else None,
            "p95_abs": _percentile([abs(d) for d in diffs], 0.95),
            "shift_sensitivity": {f"{k:+d}h": error_stats(_diffs(p, e, field, k)) for k in SHIFTS},
        }
        if field == "temperature_c":
            block["hours_abs_diff_above_reference_rmse"] = sum(abs(d) > REFERENCE_RMSE_T_C for d in diffs)
        result[field] = block
    result["grid_cells"] = {
        SOURCE_A: sorted({r["grid_cell"] for r in p.values()}),
        SOURCE_B: sorted({r["grid_cell"] for r in e.values()}),
    }
    return result


def shared_cells(records: List[Dict[str, Any]]) -> List[List[str]]:
    by_cell: Dict[tuple, set] = {}
    for r in records:
        by_cell.setdefault(r["grid_cell"], set()).add(r["location_key"])
    return [sorted(v) for v in by_cell.values() if len(v) > 1]


def compare_season(power: List[Dict[str, Any]], era5: List[Dict[str, Any]]) -> Dict[str, Any]:
    sites = sorted({r["location_key"] for r in power} | {r["location_key"] for r in era5})
    results = {s: compare_site(power, era5, s) for s in sites}
    flags = []
    for s, res in results.items():
        n_above = res["temperature_c"]["hours_abs_diff_above_reference_rmse"]
        if n_above:
            flags.append(f"{s}: {n_above} of {res['valid_pairs']} hours with |dT| above {REFERENCE_RMSE_T_C} C "
                         "(context only: NASA POWER's published hourly RMSE vs stations, not a record-level limit)")
        if res["valid_pairs"] < res["matched_hours"] or res["unmatched_hours_utc"][f"only_{SOURCE_A}"] \
                or res["unmatched_hours_utc"][f"only_{SOURCE_B}"]:
            flags.append(f"{s}: incomplete pairing")
    for group in shared_cells(power):
        flags.append(f"NASA POWER: {', '.join(group)} share one MERRA-2 grid cell; POWER gives ONE series for "
                     "them, not independent values per site")
    for group in shared_cells(era5):
        flags.append(f"ERA5-Land: {', '.join(group)} share one grid cell; their values differ only by "
                     "Open-Meteo's elevation adjustment")
    return {"sites": results, "flags": flags}


def main() -> int:
    out = {
        "purpose": "Cross-source comparison of modeled grid-cell products; not an accuracy assessment",
        "difference_convention": "NASA POWER minus ERA5-Land",
        "pairing": "main statistics: same published UTC hour (shift 0)",
        "shift_definition": "shift k: ERA5-Land at UTC hour t paired with the POWER value published for t + k",
        "shift_caveat": "a smaller error at some shift is not evidence that this shift is the correct time convention",
        "sources": {
            SOURCE_A: "NASA POWER Hourly API v2.10.5, MERRA-2, 0.5 x 0.625 deg grid, T2M/RH2M, time-standard=UTC; "
                      "whether hourly values are instantaneous or hour means, and how hours are labelled, is not "
                      "documented by POWER",
            SOURCE_B: "Open-Meteo Historical API, models=era5_land, 0.1 deg grid (native 9 km), instantaneous values, "
                      "elevation-adjusted to each requested point",
        },
        "reference_rmse_temperature_c": {
            "value": REFERENCE_RMSE_T_C,
            "meaning": "NASA POWER published hourly MERRA-2 temperature RMSE vs 2,599 NCEI ISD stations, 2001-2020; "
                       "context only, not a quality limit",
            "source": "https://power.larc.nasa.gov/docs/methodology/data/sources_meteorology/",
        },
        "seasons": {},
    }
    for key in sorted(hajj_seasons.SEASONS):
        power = load_csv(Path(f"data/raw/nasa_power/hajj_{key}_nasa_power_hourly.csv"))
        era5 = load_csv(Path(f"data/raw/hajj_{key}_era5_land_hourly.csv"))
        out["seasons"][key] = compare_season(power, era5)
    path = Path("data/samples/cross_source_comparison_nasa_power_vs_era5_land.json")
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
