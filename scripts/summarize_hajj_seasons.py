"""Build small, reviewable outputs from the collected Hajj-season data.

Status: WRITTEN, run on 2026-12-01 (outputs listed in docs/hajj_season_collection.md).

Inputs (local, not committed): data/raw/hajj_<season>_<model>_hourly.csv
Outputs (committed, small):
    data/samples/hajj_seasons_<model>_summary.json   statistics per season and site
    data/samples/hajj_1446_<model>_arafah_day_sample.csv   24 local hours of the Day of Arafah, 3 sites

Descriptive statistics only (min, mean, max). No THI thresholds or risk levels.

Run from the repository root:
    .venv\\Scripts\\python.exe -m scripts.summarize_hajj_seasons
"""

import csv
import json
import statistics
from pathlib import Path

from src.ingestion import hajj_seasons

MODEL = "era5_land"
RAW = Path("data/raw")
SAMPLES = Path("data/samples")
SAMPLE_SEASON = "1446"


def load(season_key):
    path = RAW / f"hajj_{season_key}_{MODEL}_hourly.csv"
    return list(csv.DictReader(path.open(encoding="utf-8")))


def describe(values):
    return {"min": min(values), "mean": round(statistics.fmean(values), 2), "max": max(values)}


def main():
    summary = {"model": MODEL, "statistic_scope": "valid hours inside the local Hajj window (8-13 Dhu al-Hijjah)",
               "seasons": {}}
    for key, season in hajj_seasons.SEASONS.items():
        rows = load(key)
        per_site = {}
        for site in sorted({r["location_key"] for r in rows}):
            site_rows = [r for r in rows if r["location_key"] == site and r["is_valid"] == "True"]
            temps = [float(r["temperature_c"]) for r in site_rows]
            hums = [float(r["relative_humidity_pct"]) for r in site_rows]
            arafah = [r for r in site_rows if r["dhu_al_hijjah_day"] == "9"]
            hottest = max(arafah, key=lambda r: float(r["temperature_c"]))
            per_site[site] = {
                "valid_hours": len(site_rows),
                "temperature_c": describe(temps),
                "relative_humidity_pct": describe(hums),
                "day_of_arafah_max_temperature_c": float(hottest["temperature_c"]),
                "day_of_arafah_max_temperature_time_riyadh": hottest["timestamp_riyadh"],
                "grid_cell": [float(site_rows[0]["grid_cell_latitude"]), float(site_rows[0]["grid_cell_longitude"])],
            }
        summary["seasons"][key] = {
            "local_dates": [season.local_start.isoformat(), season.local_end.isoformat()],
            "day_of_arafah": season.day_of_arafah.isoformat(),
            "sites": per_site,
        }
    out = SAMPLES / f"hajj_seasons_{MODEL}_summary.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"saved {out}")

    rows = [r for r in load(SAMPLE_SEASON) if r["dhu_al_hijjah_day"] == "9"]
    sample = SAMPLES / f"hajj_{SAMPLE_SEASON}_{MODEL}_arafah_day_sample.csv"
    with sample.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"saved {sample} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
