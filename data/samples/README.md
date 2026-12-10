# Sample files

All files here are **real outputs** of the project code. Nothing is synthetic. Each JSON raw-response sample contains a `metadata` object (request URL, parameters, `retrieved_at_utc`, source) and the unchanged API body in `response`. All were collected on **2026-12-01** (UTC). No file contains secrets or personal data. The full raw data lives in `data/raw/`, which is not committed; see `README.md` section 6 to rebuild it.

| File | Source / producer | What it is | Task |
|---|---|---|---|
| `open_meteo_historical_{mina,muzdalifah,arafat}_2024-06-01_2024-06-02.json` | Open-Meteo Historical, `best_match` | Technical smoke test (not a Hajj season). Old file-name format, without the model in the name. | 1.1 |
| `open_meteo_historical_quality_summary_2024-06-01_2024-06-02.json` | `open_meteo_historical.py` | Quality summary of the smoke test | 1.1 |
| `model_comparison_summary.json` | `scripts/compare_historical_models.py` | 5 models × 3 seasons × 3 sites: grid cells and differences | 1.2 |
| `hajj_{1444,1445,1446}_era5_land_quality_report.json` | `open_meteo_historical.py --season`, ERA5-Land | Season window, completeness, grid cells, statistics | 1.3 |
| `hajj_seasons_era5_land_summary.json` | `scripts/summarize_hajj_seasons.py` | Temperature and humidity per season and site | 1.3 |
| `hajj_1446_era5_land_arafah_day_sample.csv` | same | Day of Arafah 1446, 24 local hours, 3 sites, with UTC and Riyadh times | 1.3 |
| `open_meteo_forecast_ecmwf_ifs_{site}_sample.json` | Open-Meteo Forecast, `ecmwf_ifs`, `forecast_hours=72` | Live forecast response, run 3 (07:25 UTC) | 1.4 |
| `open_meteo_forecast_live_run1_quality_report.json`, `..._run2_...` | `open_meteo_forecast.py`, first version (`forecast_days=3`) | Runs 1 and 2: an identical rerun wrote 0 revisions | 1.4 |
| `open_meteo_forecast_live_run3_72h_quality_report.json` | `open_meteo_forecast.py`, final version | Run 3: 195 unchanged, 21 first observations | 1.4 |
| `nasa_power_mina_20250603_20250609_utc_sample.json` | NASA POWER Hourly API v2.10.5, `time-standard=UTC` | Raw response for Mina, season 1446 (identical for all 3 sites) | 1.5 |
| `hajj_{1444,1445,1446}_nasa_power_quality_report.json` | `nasa_power.py` | Season window, completeness, fill values, inferred grid cell | 1.5 |
| `cross_source_comparison_nasa_power_vs_era5_land.json` | `src/processing/cross_source_comparison.py` | Bias, MAE, RMSE, shift sensitivity, flags | 1.5 |
| `gastat_hajj_statistics.csv` | `src/ingestion/gastat_hajj.py` (values from GASTAT releases and PDFs) | 15 seasonal records (5 metrics × 3 seasons) with source and three-level verification | 1.6 |
| `gastat_hajj_quality_report.json` | same | Quality checks, identities, source manifest (URLs, HTTP status, SHA-256, retrieval time) | 1.6 |

Reports (`*_quality_report.json` and the comparison) are overwritten when their commands are run again. A rerun gives a new `retrieved_at_utc`. The values are identical as long as the provider has not revised its data; this was checked for season 1446 on 2026-12-01.

## Handoff package for Members 2–4 (Task 1.7)

Small, real extracts for the database, processing, and dashboard work are in `handoff/`. Read `handoff/README.md` for the file list, and `docs/data_collection_handoff.md` for the columns, limitations, and reproduction steps.

| File | What it gives |
|---|---|
| `handoff/historical_readings_1446_arafah_day.csv` | Day of Arafah 1446, ERA5-Land and NASA POWER side by side (144 rows) |
| `handoff/forecast_records_sample.csv` | First 12 forecast hours per site, ECMWF IFS (36 rows) |
| `handoff/forecast_revisions_sample.jsonl`, `handoff/forecast_runs_sample.jsonl` | Revision and run-log lines from the forecast store |
| `handoff/reference_locations.csv`, `handoff/reference_hajj_seasons.csv`, `handoff/reference_sources.csv` | Site, season, and source reference tables. `reference_sources.csv` labels `best_match` as `TEST_ONLY / MODEL_COMPARISON_ONLY`. |

GASTAT seasonal values are in `gastat_hajj_statistics.csv` above, not in `handoff/`.

Attribution: Open-Meteo data is under CC BY 4.0. For NASA POWER, see `docs/nasa_power.md`, section 8.
