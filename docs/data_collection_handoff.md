# Data collection handoff (Member 1 to Members 2–4)

> **Scope:** the data collection layer only. Database loading, cleaning and THI on real data, the scheduler, Docker, and the dashboard are **not** part of this handoff.
>
> **Verified (2026-12-09, offline):** `scripts/ingestion_smoke_test.py` passes **96/96 checks** (exit code 0). `python -m pytest` passes **293 tests** in the working tree. Of these, 284 are in the history up to Task 1.6, and 9 are in the new smoke-test file. Task 1.7 is committed as `c982fa0` on `feature/task-1-7-handoff`, and it is submitted for review in **PR #6** (open, targets `main`, not merged). `scripts/build_handoff_samples.py` rebuilds the files in `data/samples/handoff/`; the only differences are CRLF line endings from Windows.
>
> **Not verified here:** any database load (no PostgreSQL yet), THI on collected data, and the live APIs (they must be run on a machine with internet access). The pytest run on Windows 10/11 with Python 3.11.9 passed 293 tests, 0 failed.
>
> **Data rules:** `docs/data_contract.md` (section 0 for the summary by data kind, section 12 for open decisions).

## 1. What is ready

| Dataset | Type | Source and model | Raw location (local, not committed) | Committed sample |
|---|---|---|---|---|
| Hourly historical weather, Hajj 1444, 1445, 1446 | historical | Open-Meteo Historical API, ERA5-Land | `data/raw/hajj_<season>_era5_land_hourly.csv` | `data/samples/handoff/historical_readings_1446_arafah_day.csv` (Arafah day 1446, 3 sites, ERA5-Land and NASA POWER side by side) |
| Hourly historical weather, same seasons | historical | NASA POWER Hourly API v2.10.5, MERRA-2 | `data/raw/nasa_power/hajj_<season>_nasa_power_hourly.csv` | same file as above |
| Forecast snapshots, ECMWF IFS HRES | forecast | Open-Meteo Forecast API | `data/raw/open_meteo_forecast/` (raw envelopes) | `data/samples/handoff/forecast_records_sample.csv` (first 12 hours per site) |
| Forecast revision history | forecast (derived) | local store built by the collector | `data/state/forecast_revisions.jsonl`, `data/state/forecast_runs.jsonl` | `forecast_revisions_sample.jsonl`, `forecast_runs_sample.jsonl` |
| Official Hajj seasonal statistics, 1444–1446 (5 metrics each, 15 rows) | seasonal statistic | GASTAT releases and PDFs | `data/raw/gastat/gastat_hajj_statistics.csv` | `data/samples/gastat_hajj_statistics.csv` |
| Reference tables | reference | project | — | `reference_locations.csv`, `reference_hajj_seasons.csv`, `reference_sources.csv` |

## 2. Keep these three kinds of data apart

1. **Historical weather** (ERA5-Land, MERRA-2): model reanalysis values at a grid cell. They are not station measurements. Key column: `timestamp_utc`.
2. **Forecast** (ECMWF IFS): modelled predictions, each tied to a valid hour (`valid_time_utc`) and a collection time (`retrieved_at_utc`). They are not observations. `model_run_time_utc` is empty in every current sample, because the collector does not yet record the model run time (see section 5).
3. **Seasonal statistics** (GASTAT): one value per season per metric, for the whole season. **Never join them to hourly rows as if they were hourly counts.**

## 3. Raw data and normalized records

- **Raw:** the response as received, kept locally under `data/raw/` so the processing can be repeated without new API calls. Each JSON raw file has a `metadata` object (request URL, parameters, `retrieved_at_utc`, source) and the unchanged `response` body.
- **Normalized:** CSV and JSONL rows that follow the column names in `docs/data_contract.md`. Timestamps are UTC (`+00:00`). Riyadh time (`+03:00`) columns are for display only.

## 4. Columns of the handoff files

Column meanings follow `docs/data_contract.md`. Allowed values are defined there as well, not here.

| File | Columns |
|---|---|
| `historical_readings_1446_arafah_day.csv` | `location_key, source, model, data_type, season_key, timestamp_utc, timestamp_riyadh, temperature_c, relative_humidity_pct, is_valid, quality_issues, grid_cell_latitude, grid_cell_longitude, elevation_m, elevation_kind, retrieved_at_utc` |
| `forecast_records_sample.csv` | `location_key, source, model, data_type, valid_time_utc, valid_time_riyadh, retrieved_at_utc, model_run_time_utc, hours_after_retrieval, time_relation, temperature_c, relative_humidity_pct, is_valid, quality_issues, grid_cell_latitude, grid_cell_longitude, elevation_used_for_downscaling_m` |
| `forecast_revisions_sample.jsonl` | `change_type, changed_fields, data_type, first_seen_at_utc, first_seen_run_id, location_key, model, model_run_time_utc, previous_value_fingerprint, raw_file, relative_humidity_pct, revision, source, temperature_c, valid_time_utc, value_fingerprint` |
| `forecast_runs_sample.jsonl` | `changed, identical_to_previous_run, new_valid_times, previous_run_id, raw_files, records, retrieved_at_utc, revisions_written, run_id, skipped_missing_values, snapshot_fingerprint, unchanged` |
| `reference_locations.csv` | `location_key, name, latitude, longitude, point_role, coordinate_source, source_feature_type, accessed` |
| `reference_hajj_seasons.csv` | `season_key, hijri_year, first_dhu_al_hijjah, day_of_arafah, local_start, local_end_inclusive, local_timezone, window_start_utc, window_end_utc_exclusive, expected_hours, date_source` |
| `reference_sources.csv` | `source, model, product, data_type, spatial_grid, time_convention, licence, documentation, usage` |

Note on the two JSONL files: they contain the same content as the builder output, but they were written on Windows, so each line ends with CRLF. Parsers handle this, but the file bytes differ from a Linux rebuild.

## 5. Known limitations

- **No real changed-value revision yet.** All live forecast runs so far came from the same model run, so no `value_changed` row exists in the samples. Changed-value handling is covered only by offline tests.
- **Model run time is not recorded.** `model_run_time_utc` is empty. The collector stores `retrieved_at_utc` (collection time), which is **not** the forecast issue time. See `docs/forecast_issue_time.md`.
- **Path separators:** `raw_file` paths collected before 2026-12-01 08:30 UTC use Windows backslashes. The collector now writes forward slashes. A loader must normalise both.
- **Two field names in old run-log lines:** the first two lines of `forecast_runs_sample.jsonl` use `new_valid_times`. The final format uses `first_observations`. A loader must accept both, or skip those lines.
- **Shared grid cells:** NASA POWER gives identical values for all three sites, because they fall in one MERRA-2 cell. ERA5-Land gives identical values for Mina and Muzdalifah, because they share one cell. Do not treat these as independent measurements.
- **Grid resolution:** ERA5-Land is 0.1° (native 9 km). ECMWF IFS is 9 km. Both are representative values for a grid cell, not measurements at a site.
- **NASA POWER grid size is inferred.** `reference_sources.csv` gives 0.5 × 0.625° as an inferred cell. It has not been confirmed from the official documentation.

## 6. Reference rows that must not be loaded as weather sources

`reference_sources.csv` has 5 rows. The `usage` column says how each one may be used:

| Row | `usage` (from the file) | Load it into `weather_sources`? |
|---|---|---|
| `open-meteo-historical / era5_land` | PRIMARY historical source for Hajj seasons 1444–1446 | yes |
| `open-meteo-historical / best_match` | TEST_ONLY / MODEL_COMPARISON_ONLY | **no, not automatically.** It was used in the Task 1.1 smoke test and the Task 1.2 comparison (`docs/model_selection.md`). It must not be loaded into the season tables. |
| `nasa-power / merra2` | comparison source | yes |
| `open-meteo-forecast / ecmwf_ifs` | forecast only | yes, for forecast tables |
| `gastat` | seasonal context only | no. It goes to `hajj_statistics`. |

**Correction (Task 1.7):** the smoke test's load plan reports `weather_sources (source, model)` = **4**. That count is the three weather pairs (`era5_land`, `merra2`, `ecmwf_ifs`) plus a `("gastat", None)` entry for GASTAT. It does **not** include `best_match`. The name of the count is misleading, so it is an open item (`docs/data_contract.md`, decision 12.11).

## 7. Reproduce the handoff

Run from the repository root. The collectors need internet access. The smoke test and the handoff builder run offline.

```powershell
# Historical (Open-Meteo ERA5-Land), one season, all sites
python -m src.ingestion.open_meteo_historical --site all --season 1446

# Historical (NASA POWER), one season, all sites
python -m src.ingestion.nasa_power --site all --season 1446

# Forecast (ECMWF IFS), all sites. Use --no-tracking to skip the revision store.
python -m src.ingestion.open_meteo_forecast --site all

# GASTAT seasonal statistics (needs internet; --offline reuses saved documents)
python -m src.ingestion.gastat_hajj

# Offline checks
python -m scripts.ingestion_smoke_test          # expects "passed": true, 96 checks
python -m scripts.build_handoff_samples         # rebuilds data/samples/handoff/
python -m pytest -q                             # offline unit and integration tests
```

Seasons 1444, 1445 and 1446 can be used with `--season`. The date windows are defined in `src/ingestion/hajj_seasons.py`.

## 8. Starting points for Member 2 (database)

| Table in `docs/er_diagram.md` | Start from |
|---|---|
| `locations` | `reference_locations.csv` |
| `hajj_seasons` | `reference_hajj_seasons.csv` |
| `weather_sources` | `reference_sources.csv`, excluding GASTAT and `best_match` (section 6) |
| `weather_readings` (historical) | `historical_readings_1446_arafah_day.csv` for the sample; full data from `data/raw/` |
| forecast snapshots | `forecast_records_sample.csv`; full data from `data/raw/open_meteo_forecast/` |
| forecast revisions | `forecast_revisions_sample.jsonl` |
| `hajj_statistics` | `data/samples/gastat_hajj_statistics.csv` |

The smoke test's load plan (printed by `python -m scripts.ingestion_smoke_test`) reports these counts from the local data: `locations` 3, `hajj_seasons` 3, `weather_sources (source, model)` 4 (see section 6 for what the 4 contains), historical `weather_readings` 2592, `forecast_snapshot_records` 648, `forecast_revisions` 237, `hajj_statistics` 15. They are checks for the loader, not targets.

## 9. What is not part of this handoff

- Database schema, UPSERT, and loading (Member 2).
- Cleaning, validation module, and THI on collected data (Member 3).
- Scheduler and Docker (Member 3).
- Streamlit dashboard (Member 4).
- Review of open pull requests from other members. This handoff does not assess them.
