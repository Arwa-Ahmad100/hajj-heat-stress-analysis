# Data contract: Open-Meteo historical hourly records (DRAFT v0.1)

> **Status:** DRAFT for team review, 2026-12-01. It describes what `src/ingestion/open_meteo_historical.py` produces **today**. Database (Member 2) and Processing (Member 3) may propose changes before integration. Nothing here is a database schema yet.

## 1. Producer and consumers

| Role | Who | Uses |
|---|---|---|
| Producer | Ingestion (Member 1): `src/ingestion/open_meteo_historical.py` | — |
| Consumer | Processing (Member 3): cleaning, validation, THI | hourly records (section 3) |
| Consumer | Database (Member 2): `weather_readings`, `locations`, `weather_sources`, `ingestion_runs` | records, raw-file metadata, quality summary |

## 2. Output files

| File | Content |
|---|---|
| `data/raw/open_meteo_historical_<site>_<start>_<end>.json` | `{"metadata": {...}, "response": <API body unchanged>}`. Not committed to Git. |
| `data/raw/open_meteo_historical_quality_summary_<start>_<end>.json` | Data quality summary for the run (section 5) |
| `data/samples/...` | The same format. A small committed smoke-test sample only. |

## 3. Hourly record (output of `parse_hourly`)

One record per site per hour.

| Field | Type | Unit / format | Nullable | Meaning |
|---|---|---|---|---|
| `location_key` | str | `mina`, `muzdalifah`, `arafat` | no | Site key from `src/ingestion/locations.py` |
| `source` | str | `open-meteo-historical` | no | Data source |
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

**Rules:**
- Missing values are kept as `None`. They are never filled.
- Invalid values are kept and flagged, never dropped.
- No temperature plausibility range is applied yet. It must be documented in `docs/data_quality.md` first.
- Processing should calculate THI only where `is_valid` is true.

## 4. Raw-file metadata (`metadata` object)

| Key | Example |
|---|---|
| `source` | `open-meteo-historical` |
| `purpose` | `technical smoke test ...` or `historical collection` |
| `endpoint` | `https://archive-api.open-meteo.com/v1/archive` |
| `request_url`, `request_params` | the exact request, including `models=best_match`, `cell_selection=land`, `timezone=GMT` |
| `http_status` | `200` |
| `retrieved_at_utc` | ISO 8601 with `+00:00` |
| `location_key`, `location_name`, `location_point_role` | `mina`, `Mina`, `representative point for weather requests` |
| `location_coordinate_source` | `GeoNames 103915, PPL (populated place), accessed 2026-12-01` |
| `grid_cell` | `requested_latitude`, `requested_longitude`, `grid_cell_latitude`, `grid_cell_longitude`, `distance_requested_to_grid_cell_km`, `elevation_used_for_downscaling_m`, `model_selection`, `cell_selection` |
| `value_meaning` | `modeled values for a weather-model grid cell, not station measurements` |

## 5. Data quality summary

`sources`, `records_received`, `records_valid`, `records_with_issues`, `missing_values` (per field), `invalid_values` (per field), `duplicate_timestamps`, `first_timestamp_utc`, `last_timestamp_utc`, `retrieved_at_utc` (list), and `records_per_location` (`received`, `valid`).

## 6. Suggested mapping to the planned tables (proposal only, for Member 2)

| Contract field | Planned table.column (`docs/er_diagram.md`) |
|---|---|
| `location_key` | `locations.location_key` → `weather_readings.location_id` (FK) |
| requested latitude/longitude, coordinate source | `locations` (one row per site) |
| `source` | `weather_sources.name` → `weather_readings.source_id` (FK) |
| `timestamp_utc` | `weather_readings.timestamp_utc` |
| `temperature_c`, `relative_humidity_pct` | `weather_readings` value columns |
| `grid_cell_*`, `elevation_used_for_downscaling_m` | `weather_readings` (or a separate grid-cell table) |
| `retrieved_at_utc` | `weather_readings.retrieved_at_utc`, and `ingestion_runs` |
| quality summary | `ingestion_runs` |

Proposed natural key for UPSERT: `(location_id, source_id, timestamp_utc)`. To be confirmed by Member 2.

## 7. Open questions for the team

1. Should invalid records be stored with a flag, or kept out of `weather_readings`?
2. Pin one model (for example `era5` for all years) for consistency across seasons, or keep `best_match`?
3. Should the grid cell be stored on every row or in a separate table?
4. Should the THI result store a link to `is_valid`, or only be calculated for valid rows?
