# Data contract: Open-Meteo historical records and forecast snapshots (DRAFT v0.5)

> **Status:** DRAFT for team review, 2026-12-01. It describes what `src/ingestion/open_meteo_historical.py` produces **today**. Database (Member 2) and Processing (Member 3) may propose changes before integration. Nothing here is a database schema yet, and no SQL has been written.

## Changes from v0.4 (Task 1.6)

- New **seasonal statistics** from GASTAT (section 10), with `data_type = "seasonal_statistic"`, and three verification levels per value.
- These records have no site and no hour, and must never be joined to hourly weather as counts per hour or per site.

## Changes from v0.3 (Task 1.5)

- New historical source **NASA POWER** (section 9). Its records use the same field names as the Open-Meteo historical records, with `source = "nasa-power"`, `model = "merra2"`, and `data_type = "historical"`.
- The elevation field is `elevation_reported_m` (the value the API reports), not `elevation_used_for_downscaling_m`.
- The cross-source comparison output is described in section 9.

## Changes from v0.2 (Task 1.4)

- New **forecast** records, snapshots, and revisions (section 8). They are produced separately from the historical records, and every forecast record has `data_type = "forecast"`.
- Historical records keep `data_type = "historical"` and `timestamp_utc`. Forecast records use `valid_time_utc` and also carry `retrieved_at_utc` and `model_run_time_utc`.
- The two kinds must not be combined in one table or analysis without `data_type`.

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

## 8. Forecast records, snapshots, and revisions (new in v0.3)

Producer: `src/ingestion/open_meteo_forecast.py` and `src/ingestion/forecast_revisions.py`. Details: `docs/forecast_collection.md`.

### 8a. Forecast record (output of `parse_forecast`, one per site, model, and valid hour)

| Field | Type | Unit / format | Nullable | Meaning |
|---|---|---|---|---|
| `location_key` | str | `mina`, `muzdalifah`, `arafat` | no | Site |
| `source` | str | `open-meteo-forecast` | no | Data source |
| `model` | str | `ecmwf_ifs` (default), `ecmwf_ifs025`, `best_match` | no | Forecast model requested |
| `data_type` | str | `forecast` | no | Never `historical` |
| `valid_time_utc` | datetime (tz-aware) | UTC | no | The hour the forecast describes (instant value) |
| `retrieved_at_utc` | datetime (tz-aware) | UTC | no | When our collector received the response |
| `model_run_time_utc` | datetime or null | UTC | **always null** | Not reported by the Forecast API, so never filled from `retrieved_at_utc` |
| `hours_after_retrieval` | float | hours | no | `valid_time_utc − retrieved_at_utc`. Negative for past hours. Not a lead time. |
| `time_relation` | str | `past`, `current`, `future` | no | Relative to `retrieved_at_utc`. `current` is the hour slot containing the retrieval time. With the default `forecast_hours=72`, each site has 1 current and 71 future hours. |
| `temperature_c` | float | °C | yes | `temperature_2m` |
| `relative_humidity_pct` | int or float | % | yes | `relative_humidity_2m` |
| `is_valid`, `quality_issues` | bool, list[str] | — | no | Same rules as historical records |
| `grid_cell_latitude`, `grid_cell_longitude` | float | degrees WGS84 | no | Validated, at most 50 km from the requested point |
| `elevation_used_for_downscaling_m` | float | m | yes | 90 m DEM elevation at the requested point |

**Duplicate key within one collection:** `(location_key, model, valid_time_utc)`. A duplicate timestamp in a response is rejected.

**Request window:** `forecast_hours=72` (default): 72 hourly steps from the current UTC hour, with no past hours. A site that does not return exactly that number of hours is a failure. The quality summary reports `time_relation_counts` (past, current, future) in total and per site.

### 8b. Raw forecast file

- Name: `data/raw/open_meteo_forecast/open_meteo_forecast_<model>_<site>_<YYYYMMDDTHHMMSSZ>.json`.
- `metadata` holds the same provenance keys as a historical file, plus:
  - `data_type` and `run_id`;
  - `model_run_time_utc: null` and `model_run_time_note`;
  - `model_metadata.before_request` and `model_metadata.after_request`: the server-reported latest run, as context only.

### 8c. Revision (one line in `data/state/forecast_revisions.jsonl`)

| Field | Meaning |
|---|---|
| `location_key`, `model`, `valid_time_utc` | Logical key |
| `revision` | 1, 2, 3, … per key. A new number only when the values change. |
| `change_type` | `first_observation` (revision 1: first time this key is seen) or `value_changed` (a later revision with different values) |
| `changed_fields` | `[]` for a first observation; otherwise `["temperature_c"]`, `["relative_humidity_pct"]`, or both |
| `temperature_c`, `relative_humidity_pct` | Values of this revision (°C, %) |
| `value_fingerprint`, `previous_value_fingerprint` | SHA-256 of the values only, never of times or ids |
| `first_seen_at_utc`, `first_seen_run_id`, `raw_file` | Provenance: the collection that first returned these values |
| `model_run_time_utc` | null. A revision is **not** a model run. |
| `data_type`, `source` | `forecast`, `open-meteo-forecast` |

**Suggested UPSERT keys (for Member 2; no SQL written):**
- revisions table: `(location_id, source_id, model, valid_time_utc, revision)`;
- optional "latest forecast" view: `(location_id, source_id, model, valid_time_utc)`, holding the highest revision.

### 8d. Run log (one line per run in `data/state/forecast_runs.jsonl`)

- `run_id` and `retrieved_at_utc`;
- `snapshot_fingerprint`, `identical_to_previous_run`, `previous_run_id`;
- counts: `records`, `first_observations`, `changed`, `unchanged`, `skipped_missing_values`, `revisions_written`;
- `raw_files`.

This maps to `ingestion_runs`. A `run_id` already in the log is not applied again.

**Rules for the JSONL store:**
- Both files are append-only and are never edited.
- An unfinished last line is moved to `<file>.partial-<n>` before the next append.
- A broken line in the middle of a file raises an error.
- Moving to PostgreSQL keeps the same natural keys, and the load is idempotent: `docs/forecast_collection.md`, section 7.

## 9. NASA POWER historical records (new in v0.4)

Producer: `src/ingestion/nasa_power.py`. Details: `docs/nasa_power.md`.

| Field | Type | Unit / format | Nullable | Meaning |
|---|---|---|---|---|
| `location_key` | str | `mina`, `muzdalifah`, `arafat` | no | Site |
| `source` | str | `nasa-power` | no | Data source |
| `model` | str | `merra2` | no | Product behind the values (`header.sources = ["MERRA2", "POWER"]`) |
| `data_type` | str | `historical` | no | |
| `timestamp_utc` | datetime (tz-aware) | UTC, from key `YYYYMMDDHH` with `time-standard=UTC` | no | Valid hour. Whether it is an instant or an hourly mean is not documented in the pages read. |
| `temperature_c` | float | °C (`T2M`, unit `C`) | yes | `None` when the API gave the fill value |
| `relative_humidity_pct` | float | % (`RH2M`) | yes | `None` when the API gave the fill value |
| `is_valid`, `quality_issues` | bool, list[str] | — | no | Includes `"<field>: fill value -999.0"` |
| `grid_cell_latitude`, `grid_cell_longitude` | float | degrees | no | **Inferred** MERRA-2 cell centre, (21.5, 40.0) for all three sites |
| `elevation_reported_m` | float | m | yes | `geometry.coordinates[2]` (592.96 m) |
| `retrieved_at_utc` | datetime (tz-aware) | UTC | no | Collection time |

- Season CSV: `data/raw/nasa_power/hajj_<season>_nasa_power_hourly.csv`. It has the same columns as the ERA5-Land season CSV, except that `elevation_reported_m` replaces `elevation_used_for_downscaling_m`.
- Duplicate key: `(location_key, model, timestamp_utc)`. The proposed UPSERT key is the same as for the other historical sources: `(location_id, source_id, model, timestamp_utc)`.
- Because all three sites share one MERRA-2 cell, three rows per hour carry identical values. They are kept per site for joins, and the report flags them (`sites_with_identical_series`).

**Cross-source comparison output** (`data/samples/cross_source_comparison_nasa_power_vs_era5_land.json`):
- per season and site:
  - record and pairing counts: `records`, `matched_hours`, `valid_pairs`, `unmatched_hours_utc`, `pairs_excluded_as_invalid`;
  - per variable: means per source, `n`, `mean_bias`, `mae`, `rmse`, `max_abs`, `max_abs_at_utc`, and `p95_abs`;
  - `shift_sensitivity` for `-1h`, `+0h`, and `+1h`: ERA5-Land at t paired with POWER published for t + k, each with the same statistics;
  - `hours_abs_diff_above_reference_rmse` (temperature only, context only);
  - `grid_cells`;
- `flags` for each season.

Values from the two sources are never combined into one series.

## 10. GASTAT seasonal Hajj statistics (new in v0.5)

Producer: `src/ingestion/gastat_hajj.py`. Values: `data/reference/gastat_hajj_official_values.csv`. Details: `docs/gastat_hajj_statistics.md`.

One record per season and metric.

| Field | Type | Example | Meaning |
|---|---|---|---|
| `season_key` | str | `1445` | Hijri year; the same key as `src/ingestion/hajj_seasons.py` |
| `season_hijri` | int | 1445 | |
| `season_gregorian_year` | int | 2024 | Year of the season (from `hajj_seasons.py`), **not** the publication year |
| `metric_code` | str | `total_pilgrims`, `internal_pilgrims`, `external_pilgrims`, `male_pilgrims`, `female_pilgrims` | |
| `metric_value` | int | 1833164 | Non-negative integer |
| `unit` | str | `pilgrims` | Persons |
| `geographic_scope` | str | `hajj_season_total_saudi_arabia` | **Not** per site |
| `temporal_scope` | str | `whole Hajj season (not hourly, not daily)` | |
| `source`, `data_type` | str | `gastat`, `seasonal_statistic` | |
| `source_id`, `source_url`, `source_title`, `source_kind` | str | `gastat_publication_2024`, https URL, title, `publication_pdf` or `news_release_html` | Primary official source |
| `publication_date` | str or null | `2024-06-15` | As shown on the source; null when not shown |
| `data_basis` | str | `administrative records from the Ministry of Interior` | As stated by GASTAT |
| `verification_status` | str | `metric_context_verified`, `numeric_presence_only`, or `not_found_in_retrieved_text` | Strongest verification level reached (see `docs/gastat_hajj_statistics.md` section 4) |
| `metric_context_sources` | list[str] | `["gastat_news_1445", "gastat_publication_2024"]` | Sources where a label phrase links the value to the metric |
| `numeric_presence_sources` | list[str] | `["gastat_news_1445", "gastat_publication_2024"]` | Sources that contain the number |
| `season_context_sources` | list[str] | `["gastat_news_1445", "gastat_publication_2024"]` | Sources of the season whose text contains the Hijri year |
| `human_review` | str | empty, or `checked against PDF p.3 by Member X, 2026-12-02` | Filled only when a person has reviewed the value |
| `retrieved_at_utc` | str | ISO 8601 UTC | When the primary source was downloaded |
| `extraction_method` | str | reference table plus automatic text check | |

**Rules:**
- **Unique and UPSERT key:** `(season_key, metric_code, geographic_scope)`. Proposed table: `hajj_statistics`, with a foreign key to `hajj_seasons` (`docs/er_diagram.md`).
- **Checks:**
  - internal + external = total;
  - male + female = total.

  A mismatch is reported and never corrected silently.
- **Joining:**
  - **Allowed:** by `season_key` only, to show seasonal context next to that season's weather or THI summaries.
  - **Forbidden:**
    - joining on hour or site;
    - dividing totals among Mina, Muzdalifah, and Arafat;
    - treating a seasonal total as the number of people present at a given hour.
