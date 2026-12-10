"""Build the small Data Collection Handoff package in data/samples/handoff/.

Status: WRITTEN and run on 2026-12-01. Every value comes from real collected data:
    - reference tables from the project code (sites, Hajj seasons, source/model registry);
    - historical rows from data/raw/hajj_1446_*_hourly.csv (Open-Meteo ERA5-Land and NASA POWER);
    - forecast rows from the committed real forecast samples (data/samples/open_meteo_forecast_*_sample.json);
    - forecast revisions and runs from the local revision store data/state/.
Nothing is synthetic. GASTAT is not copied: its sample is data/samples/gastat_hajj_statistics.csv.

Run from the repository root (offline; needs the local data/raw and data/state from the collectors):
    .venv\\Scripts\\python.exe -m scripts.build_handoff_samples
"""

import csv
import json
from datetime import datetime
from pathlib import Path

from src.ingestion import hajj_seasons
from src.ingestion import open_meteo_forecast as fc
from src.ingestion.locations import LOCATIONS

OUT = Path("data/samples/handoff")
SEASON = "1446"
FORECAST_HOURS_PER_SITE = 12

SOURCES = [
    # source, model, product, data_type, grid, time convention, licence, documentation, usage
    ("open-meteo-historical", "era5_land", "ECMWF ERA5-Land via Open-Meteo Historical API", "historical",
     "0.1 deg (native 9 km), elevation-adjusted", "instantaneous at the UTC hour", "CC BY 4.0",
     "docs/hajj_season_collection.md",
     "PRIMARY historical source for Hajj seasons 1444-1446"),
    ("open-meteo-historical", "best_match", "Open-Meteo best_match (Task 1.1 smoke test and Task 1.2 comparison)",
     "historical", "depends on period", "instantaneous at the UTC hour", "CC BY 4.0", "docs/model_selection.md",
     "TEST_ONLY / MODEL_COMPARISON_ONLY: not loaded automatically into PostgreSQL season tables"),
    ("nasa-power", "merra2", "NASA POWER Hourly API v2.10.5, MERRA-2", "historical",
     "0.5 x 0.625 deg (inferred cell)", "UTC hour label; instant vs hourly mean not documented", "NASA POWER reference",
     "docs/nasa_power.md",
     "comparison source for ERA5-Land (same hours, never merged into one series)"),
    ("open-meteo-forecast", "ecmwf_ifs", "ECMWF IFS HRES via Open-Meteo Forecast API", "forecast",
     "9 km, elevation-adjusted", "instantaneous at the UTC valid hour", "CC BY 4.0", "docs/forecast_collection.md",
     "forecast only: never mixed with historical records"),
    ("gastat", "", "GASTAT official Hajj statistics (releases and PDFs)", "seasonal_statistic",
     "whole Hajj season, Saudi Arabia", "whole season", "official statistics, cite GASTAT",
     "docs/gastat_hajj_statistics.md",
     "seasonal context only: goes to hajj_statistics, not to weather sources"),
]


def write(path: Path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)
    print(f"saved {path} ({len(rows)} rows)")


def reference_tables():
    write(OUT / "reference_locations.csv", [
        {"location_key": l.key, "name": l.name, "latitude": l.latitude, "longitude": l.longitude,
         "point_role": l.point_role, "coordinate_source": f"{l.source} {l.source_id}",
         "source_feature_type": l.source_feature_type, "accessed": l.accessed} for l in LOCATIONS.values()],
        ["location_key", "name", "latitude", "longitude", "point_role", "coordinate_source", "source_feature_type",
         "accessed"])
    rows = []
    for s in hajj_seasons.SEASONS.values():
        start, end = hajj_seasons.season_window_utc(s)
        rows.append({"season_key": s.key, "hijri_year": s.hijri_year, "first_dhu_al_hijjah": s.first_dhu_al_hijjah,
                     "day_of_arafah": s.day_of_arafah, "local_start": s.local_start, "local_end_inclusive": s.local_end,
                     "local_timezone": hajj_seasons.LOCAL_TIMEZONE_NAME, "window_start_utc": start.isoformat(),
                     "window_end_utc_exclusive": end.isoformat(), "expected_hours": hajj_seasons.expected_hours(start, end),
                     "date_source": s.announcement_source})
    write(OUT / "reference_hajj_seasons.csv", rows, list(rows[0]))
    cols = ["source", "model", "product", "data_type", "spatial_grid", "time_convention", "licence", "documentation",
            "usage"]
    write(OUT / "reference_sources.csv", [dict(zip(cols, s)) for s in SOURCES], cols)


HIST_COLUMNS = ["location_key", "source", "model", "data_type", "season_key", "timestamp_utc", "timestamp_riyadh",
                "temperature_c", "relative_humidity_pct", "is_valid", "quality_issues", "grid_cell_latitude",
                "grid_cell_longitude", "elevation_m", "elevation_kind", "retrieved_at_utc"]


def historical_sample():
    rows = []
    for path, elev_col, elev_kind in (
            (Path(f"data/raw/hajj_{SEASON}_era5_land_hourly.csv"), "elevation_used_for_downscaling_m",
             "90 m DEM at requested point (downscaling)"),
            (Path(f"data/raw/nasa_power/hajj_{SEASON}_nasa_power_hourly.csv"), "elevation_reported_m",
             "reported by API (grid cell)")):
        for r in csv.DictReader(path.open(encoding="utf-8")):
            if r["dhu_al_hijjah_day"] != "9":  # Day of Arafah, 24 local hours
                continue
            rows.append({"location_key": r["location_key"], "source": r["source"], "model": r["model"],
                         "data_type": r["data_type"], "season_key": r["hajj_season"], "timestamp_utc": r["timestamp_utc"],
                         "timestamp_riyadh": r["timestamp_riyadh"], "temperature_c": r["temperature_c"],
                         "relative_humidity_pct": r["relative_humidity_pct"], "is_valid": r["is_valid"],
                         "quality_issues": r["quality_issues"], "grid_cell_latitude": r["grid_cell_latitude"],
                         "grid_cell_longitude": r["grid_cell_longitude"], "elevation_m": r[elev_col],
                         "elevation_kind": elev_kind, "retrieved_at_utc": r["retrieved_at_utc"]})
    write(OUT / f"historical_readings_{SEASON}_arafah_day.csv", rows, HIST_COLUMNS)


FC_COLUMNS = ["location_key", "source", "model", "data_type", "valid_time_utc", "valid_time_riyadh", "retrieved_at_utc",
              "model_run_time_utc", "hours_after_retrieval", "time_relation", "temperature_c", "relative_humidity_pct",
              "is_valid", "quality_issues", "grid_cell_latitude", "grid_cell_longitude",
              "elevation_used_for_downscaling_m"]


def forecast_sample():
    rows = []
    for path in sorted(Path("data/samples").glob("open_meteo_forecast_ecmwf_ifs_*_sample.json")):
        env = json.loads(path.read_text(encoding="utf-8"))
        meta = env["metadata"]
        recs = fc.parse_forecast(env["response"], LOCATIONS[meta["location_key"]],
                                 datetime.fromisoformat(meta["retrieved_at_utc"]), meta["model"])
        for r in recs[:FORECAST_HOURS_PER_SITE]:
            rows.append({**{k: r[k] for k in FC_COLUMNS if k in r},
                         "valid_time_utc": r["valid_time_utc"].isoformat(),
                         "valid_time_riyadh": r["valid_time_utc"].astimezone(hajj_seasons.LOCAL_TZ).isoformat(),
                         "retrieved_at_utc": r["retrieved_at_utc"].isoformat(), "model_run_time_utc": "",
                         "quality_issues": "; ".join(r["quality_issues"])})
    write(OUT / "forecast_records_sample.csv", rows, FC_COLUMNS)


def revision_sample():
    lines = Path("data/state/forecast_revisions.jsonl").read_text(encoding="utf-8").splitlines()
    typed = [l for l in lines if '"change_type"' in l]  # lines written by the final version of the store
    (OUT / "forecast_revisions_sample.jsonl").write_text("\n".join(typed) + "\n", encoding="utf-8")
    print(f"saved {OUT / 'forecast_revisions_sample.jsonl'} ({len(typed)} lines)")
    runs = Path("data/state/forecast_runs.jsonl").read_text(encoding="utf-8")
    (OUT / "forecast_runs_sample.jsonl").write_text(runs, encoding="utf-8")
    print(f"saved {OUT / 'forecast_runs_sample.jsonl'} ({len(runs.splitlines())} lines)")


def main():
    reference_tables()
    historical_sample()
    forecast_sample()
    revision_sample()


if __name__ == "__main__":
    main()
