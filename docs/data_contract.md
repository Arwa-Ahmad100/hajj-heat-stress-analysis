# Data contract: Open-Meteo historical hourly records (DRAFT v0.2)

> **Status:** DRAFT for team review, 2026-12-01. It describes what `src/ingestion/open_meteo_historical.py` produces **today**. Database (Member 2) and Processing (Member 3) may propose changes before integration. Nothing here is a database schema yet, and no SQL has been written.

## Changes from v0.1 (Task 1.3)

| Change | Backward compatible? |
|---|---|
| New field `model` on every record, and `metadata.model` in raw files | Yes. Fields are only added. |
| `metadata.grid_cell.model_selection` renamed to `metadata.grid_cell.model` | **No.** The Task 1.1 sample files still use `model_selection` and keep `request_params.models`. |
| Default model changed from `best_match` to `era5_land` (team decision after Task 1.2) | **No.** Runs without `--model` now return ERA5-Land values. Use `--model best_match` to reproduce Task 1.1. |
| Raw file name now includes the model: `open_meteo_historical_<model>_<site>_<start>_<end>.json` | **No.** The Task 1.1 sample files keep their old names. |
| `parse_hourly(body, location, retrieved_at_utc, model)` and `grid_cell_info(location, body, model)` take a required `model` argument | **No** for Python callers. It is required on purpose, so that a record can never get the wrong model by default. |
| A response in which a requested variable is null for **every** hour (or that has no hours) is rejected as a failure, even with HTTP 200 | New rule. Partly-null responses are still kept and flagged. |
| New Hajj-season mode: `--season`, with local-window filtering, a completeness check, a season CSV, and a season quality report | New output |
| Quality summary: new `models` and `records_per_model_and_location`; duplicates counted per (model, location, timestamp) | Yes. Fields are only added. |

## 1. Producer and consumers

| Role | Who | Uses |
|---|---|---|
| Producer | Ingestion (Member 1): `src/ingestion/open_meteo_historical.py`, `src/ingestion/hajj_seasons.py` | — |
| Consumer | Processing (Member 3): cleaning, validation, THI | hourly records (section 3) or the season CSV |
| Consumer | Database (Member 2): `weather_readings`, `locations`, `weather_sources`, `hajj_seasons`, `ingestion_runs` | records, raw-file metadata, quality report |

## 2. Output files

| File | Content | In Git? |
|---|---|---|
| `data/raw/open_meteo_historical_<model>_<site>_<start>_<end>.json` | `{"metadata": {...}, "response": <API body unchanged>}` | no |
| `data/raw/hajj_<season>_<model>_hourly.csv` | Hourly records inside the local season window, all sites (section 3b) | no |
| `<report-dir>/hajj_<season>_<model>_quality_report.json` | Season quality report (section 5) | yes (in `data/samples/`, small) |
| `<report-dir>/open_meteo_historical_<model>_quality_summary_<start>_<end>.json` | Quality summary for a date-range run | — |
| `data/samples/hajj_seasons_<model>_summary.json`, `data/samples/hajj_1446_<model>_arafah_day_sample.csv` | Small reviewable outputs made by `scripts/summarize_hajj_seasons.py` | yes |

## 3. Hourly record (output of `parse_hourly`)

One record per site, per model, per hour.

| Field | Type | Unit / format | Nullable | Meaning |
|---|---|---|---|---|
| `location_key` | str | `mina`, `muzdalifah`, `arafat` | no | Site key from `src/ingestion/locations.py` |
| `source` | str | `open-meteo-historical` | no | Data source |
| `model` | str | `era5_land`, `ecmwf_ifs`, `era5`, `era5_seamless`, `best_match` | no | **New in v0.2.** The weather model that produced the value |
| `data_type` | str | `historical` | no | Kept separate from `forecast` (CLAUDE.md §5) |
| `timestamp_utc` | datetime (tz-aware) | UTC | no | Valid hour. The value is an instant value at this hour. |
| `temperature_c` | float | °C | **yes** | `temperature_2m` |
| `relative_humidity_pct` | int or float | % | **yes** | `relative_humidity_2m` |
| `is_valid` | bool | — | no | True when `quality_issues` is empty |
| `quality_issues` | list[str] | — | no | For example `temperature_c: missing` or `relative_humidity_pct: outside 0-100 (101)` |
| `grid_cell_latitude` | float | degrees WGS84 | yes | Centre of the model grid cell used |
| `grid_cell_longitude` | float | degrees WGS84 | yes | Centre of the model grid cell used |
| `elevation_used_for_downscaling_m` | float | m | yes | 90 m DEM elevation at the requested point. Not the grid-cell elevation. |
| `retrieved_at_utc` | datetime (tz-aware) | UTC | no | Collection time. It is **not** a forecast issue time. |

### 3b. Season CSV columns

The CSV has all fields above, plus:
- `hajj_season`: Hijri year, for example `1446`.
- `dhu_al_hijjah_day`: 8 to 13, from the local date.
- `timestamp_riyadh`: display time, ISO 8601 with `+03:00`.

`timestamp_utc` is written with `+00:00`, and `quality_issues` is joined with `; `.

**Rules:**
- Missing values are kept as `None` or an empty cell. They are never filled.
- Invalid values are kept and flagged, never dropped.
- If a variable is null for every hour, the whole response is rejected and nothing is saved for that site.
- No temperature plausibility range is applied yet. It must be documented in `docs/data_quality.md` first.
- Processing should calculate THI only where `is_valid` is true.
- **Never mix models in one analysis.** Filter on `model`. ERA5-Land is the primary model, and ECMWF IFS is for comparison only.

## 4. Raw-file metadata (`metadata` object)

| Key | Example |
|---|---|
| `source` | `open-meteo-historical` |
| `model` | `era5_land` (new in v0.2) |
| `purpose` | `Hajj season 1446 AH collection`, `technical smoke test ...`, or `historical collection` |
| `endpoint` | `https://archive-api.open-meteo.com/v1/archive` |
| `request_url`, `request_params` | the exact request, including `models`, `cell_selection=land`, `timezone=GMT` |
| `http_status` | `200` |
| `retrieved_at_utc` | ISO 8601 with `+00:00` |
| `location_key`, `location_name`, `location_point_role` | `mina`, `Mina`, `representative point for weather requests` |
| `location_coordinate_source` | `GeoNames 103915, PPL (populated place), accessed 2026-12-01` |
| `grid_cell` | `requested_latitude`, `requested_longitude`, `grid_cell_latitude`, `grid_cell_longitude`, `distance_requested_to_grid_cell_km`, `elevation_used_for_downscaling_m`, `model`, `cell_selection` |
| `hajj_season` (season mode only) | `key`, `hijri_year`, `local_timezone`, `local_start`, `local_end_inclusive`, `window_start_utc`, `window_end_utc_exclusive`, `expected_hours`, `day_of_arafah`, `date_source`, `umm_al_qura_check`, `derivation` |
| `value_meaning` | `modeled values for a weather-model grid cell, not station measurements` |

## 5. Data quality summary and season report

**Quality summary:**
- record counts: `sources`, `models`, `records_received`, `records_valid`, `records_with_issues`;
- per-field counts: `missing_values`, `invalid_values`;
- `duplicate_timestamps`, counted per model, location, and timestamp;
- time span: `first_timestamp_utc`, `last_timestamp_utc`, and the `retrieved_at_utc` list;
- per-group counts: `records_per_location` and `records_per_model_and_location`, each with `received` and `valid`.

**Season report** (`hajj_<season>_<model>_quality_report.json`):
- `season`: the window and the date source;
- `model`;
- `quality_summary`;
- per site: hours returned by the API, hours in the window, expected hours, `complete`, `missing_hours_utc`, `grid_cell`, and descriptive `statistics`;
- `sites_sharing_a_grid_cell` and `failures`.

## 6. Suggested mapping and UPSERT key (proposal only, for Member 2; no SQL written)

| Contract field | Planned table.column (`docs/er_diagram.md`) |
|---|---|
| `location_key` | `locations.location_key` → `weather_readings.location_id` (FK) |
| requested latitude/longitude, coordinate source | `locations` (one row per site) |
| `source` + `model` | `weather_sources` (one row per source and model, for example "open-meteo-historical / era5_land") → `weather_readings.source_id` (FK), **or** a separate `model` column in `weather_readings` |
| `timestamp_utc` | `weather_readings.timestamp_utc` |
| `temperature_c`, `relative_humidity_pct` | `weather_readings` value columns |
| `grid_cell_*`, `elevation_used_for_downscaling_m` | `weather_readings` (or a separate grid-cell table) |
| `retrieved_at_utc` | `weather_readings.retrieved_at_utc`, and `ingestion_runs` |
| season dates and sources | `hajj_seasons` |
| quality report | `ingestion_runs` |

**Proposed natural key for UPSERT:** `(location_id, source_id, model, timestamp_utc)`.
- If `model` is folded into `weather_sources` (one source row per model), the key stays `(location_id, source_id, timestamp_utc)`, and `source_id` already identifies the model.
- Either way, `model` must be part of the identity. Otherwise an ERA5-Land value and an IFS value for the same site and hour would overwrite each other.
- A rerun of the same model and hour updates the row (idempotent). Member 2 decides between the two options.

## 7. Open questions for the team

1. Should invalid records be stored with a flag, or kept out of `weather_readings`?
2. Store `model` as a column, or as one `weather_sources` row per model?
3. Should the grid cell be stored on every row or in a separate table?
4. Should the THI result store a link to `is_valid`, or only be calculated for valid rows?
5. Should the ECMWF IFS comparison runs for the same seasons be stored in the same table (with `model` in the key) or kept outside the database?
