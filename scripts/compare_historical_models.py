"""Task 1.2 experiment: compare Open-Meteo historical models for the Hajj sites.

Status: EXPERIMENT (not part of the pipeline). Run once on 2026-12-01; results in
docs/model_selection.md and data/samples/model_comparison_summary.json.

It reuses the Task 1.1 collector functions and changes only the `models` parameter.
Raw responses are written to data/raw/model_comparison/ (not committed).

Run from the repository root:
    .venv\\Scripts\\python.exe -m scripts.compare_historical_models
"""

import json
import statistics
from datetime import date, datetime, timezone
from pathlib import Path

import requests

from src.ingestion import open_meteo_historical as om
from src.ingestion.locations import LOCATIONS

MODELS = ["best_match", "ecmwf_ifs", "era5", "era5_land", "era5_seamless"]

# Hajj days 8-13 Dhu al-Hijjah. Day of Arafah (9 Dhu al-Hijjah) from the Saudi Supreme Court
# announcements (see docs/model_selection.md); the other days follow by day count.
SEASONS = {
    "1444 AH (2023)": (date(2023, 6, 26), date(2023, 7, 1)),
    "1445 AH (2024)": (date(2024, 6, 14), date(2024, 6, 19)),
    "1446 AH (2025)": (date(2025, 6, 4), date(2025, 6, 9)),
}

RAW_DIR = Path("data/raw/model_comparison")
SUMMARY_PATH = Path("data/samples/model_comparison_summary.json")


def stats(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return {"min": None, "mean": None, "max": None}
    return {"min": min(vals), "mean": round(statistics.fmean(vals), 2), "max": max(vals)}


def diff_vs(reference, other):
    pairs = [(a, b) for a, b in zip(reference, other) if a is not None and b is not None]
    if not pairs:
        return None
    diffs = [abs(a - b) for a, b in pairs]
    return {
        "mean_abs_diff": round(statistics.fmean(diffs), 2),
        "max_abs_diff": round(max(diffs), 2),
        "identical_share": round(sum(d == 0 for d in diffs) / len(diffs), 3),
    }


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    retrieved = datetime.now(timezone.utc)
    rows = []
    with requests.Session() as session:
        for season, (start, end) in SEASONS.items():
            for key, location in LOCATIONS.items():
                series = {}
                for model in MODELS:
                    params = om.build_params(location, start, end)
                    params["models"] = model
                    result = om.fetch(params, session=session)
                    body = result["body"]
                    (RAW_DIR / f"{start.year}_{key}_{model}.json").write_text(
                        json.dumps({"request_url": result["url"], "retrieved_at_utc": retrieved.isoformat(),
                                    "response": body}, indent=1), encoding="utf-8")
                    records = om.parse_hourly(body, location, retrieved)
                    summary = om.quality_summary(records)
                    cell = om.grid_cell_info(location, body)
                    t = [r["temperature_c"] for r in records]
                    rh = [r["relative_humidity_pct"] for r in records]
                    series[model] = (t, rh)
                    rows.append({
                        "season": season, "site": key, "model": model,
                        "start": start.isoformat(), "end": end.isoformat(),
                        "hours": summary["records_received"], "valid": summary["records_valid"],
                        "missing": summary["missing_values"],
                        "grid_cell": [cell["grid_cell_latitude"], cell["grid_cell_longitude"]],
                        "distance_km": cell["distance_requested_to_grid_cell_km"],
                        "elevation_used_m": cell["elevation_used_for_downscaling_m"],
                        "temperature_c": stats(t), "relative_humidity_pct": stats(rh),
                    })
                ref_t, ref_rh = series["best_match"]
                for row in rows[-len(MODELS):]:
                    t, rh = series[row["model"]]
                    row["vs_best_match"] = {"temperature_c": diff_vs(ref_t, t), "relative_humidity_pct": diff_vs(ref_rh, rh)}

    # Site comparison under each model: are the 3 sites in distinct cells, and how do they rank?
    site_view = []
    for season in SEASONS:
        for model in MODELS:
            sel = [r for r in rows if r["season"] == season and r["model"] == model]
            cells = {tuple(r["grid_cell"]) for r in sel}
            ranking = sorted(sel, key=lambda r: r["temperature_c"]["mean"], reverse=True)
            site_view.append({
                "season": season, "model": model, "distinct_grid_cells": len(cells),
                "sites_by_mean_temperature": [(r["site"], r["temperature_c"]["mean"]) for r in ranking],
            })

    out = {
        "purpose": "Task 1.2 model comparison experiment; not a heat stress finding",
        "retrieved_at_utc": retrieved.isoformat(),
        "endpoint": om.BASE_URL,
        "common_params": {"hourly": "temperature_2m,relative_humidity_2m", "timezone": "GMT", "cell_selection": "land"},
        "models": MODELS,
        "seasons": {k: [a.isoformat(), b.isoformat()] for k, (a, b) in SEASONS.items()},
        "rows": rows,
        "site_comparison": site_view,
    }
    SUMMARY_PATH.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"saved {SUMMARY_PATH} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
