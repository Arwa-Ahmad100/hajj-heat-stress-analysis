# ER diagram and schema

> **Status:**
> - `sql/hajj_schema.sql`: **TESTED.** 2026-12-01, on a temporary PostgreSQL 19.0 instance (`psql -v ON_ERROR_STOP=1 -f sql/hajj_schema.sql` on an empty database): 8 tables, 8 foreign keys, 1 view; every check in `sql/data_quality_checks.sql` returned PASS or 0. Also built inside an isolated schema by `tests/test_database_integration.py` (8 passed with `TEST_DATABASE_URL`).
> - Project database `hajj_heat_stress_v2`: brought to this schema by `sql/migrations/001_align_with_team_contract.sql` in pgAdmin on 2026-12-01 by Member 2 (72 weather readings and 15 statistics kept, quality checks passed). The diagram below was exported from it after the migration.
> - Tables filled by tested code so far: `locations`, `weather_sources`, `hajj_seasons`, `weather_readings`, `hajj_statistics` (`src/database`, `sql/load_*.sql`).
> - `forecast_revisions` and `heat_stress_results` are filled by Member 3's code on `feature/processing-cleaning` (`src/processing/load_forecasts.py`, `src/processing/store_thi.py`), not on this branch.
> - `ingestion_runs`: table exists, **no code writes to it yet (NOT STARTED).**

Source of truth: `sql/hajj_schema.sql`. Field names follow `docs/data_contract.md` (DRAFT v0.5).

## Diagram

![ER diagram exported from pgAdmin, database hajj_heat_stress_v2 after migration 001](hajj_erd.png)

`docs/hajj_erd.png`: pgAdmin ERD Tool, exported by Member 2 on 2026-12-01 after migration 001.

Keys and relationships only (all columns are listed in the tables below):

```mermaid
erDiagram
    locations ||--o{ weather_readings : "location_id"
    weather_sources ||--o{ weather_readings : "source_id"
    hajj_seasons |o--o{ weather_readings : "season_id (nullable)"
    locations ||--o{ forecast_revisions : "location_id"
    weather_sources ||--o{ forecast_revisions : "source_id"
    weather_sources |o--o{ ingestion_runs : "source_id (nullable)"
    hajj_seasons ||--o{ hajj_statistics : "season_id"
    weather_readings ||--o| heat_stress_results : "weather_id (unique)"

    locations {
        integer location_id PK
        varchar location_key UK
    }
    weather_sources {
        integer source_id PK
        text source_name
        text model
        text data_type
    }
    hajj_seasons {
        integer season_id PK
        text season_key UK
        integer hijri_year UK
    }
    weather_readings {
        bigint weather_id PK
        integer location_id FK
        integer source_id FK
        integer season_id FK
        timestamptz timestamp_utc
    }
    forecast_revisions {
        bigint forecast_revision_id PK
        integer location_id FK
        integer source_id FK
        timestamptz valid_time_utc
        integer revision
    }
    hajj_statistics {
        bigint statistic_id PK
        integer season_id FK
        text metric_code
        text geographic_scope
    }
    heat_stress_results {
        bigint result_id PK
        bigint weather_id FK
    }
    ingestion_runs {
        text run_id PK
        integer source_id FK
    }
```

## Table count: 8 tables and 1 view

| # | Table | Holds | Natural (UPSERT) key |
|---|---|---|---|
| 1 | `locations` | The three representative points (Mina, Muzdalifah, Arafat), from `src/ingestion/locations.py` | `location_key` |
| 2 | `weather_sources` | One row per source, model and data type | `(source_name, model, data_type)` |
| 3 | `hajj_seasons` | Seasons 1444–1446 AH, from `src/ingestion/hajj_seasons.py` | `season_key` |
| 4 | `ingestion_runs` | Collection runs and quality summaries | `run_id` |
| 5 | `weather_readings` | **Historical** hourly records only (contract sections 3 and 9) | `(location_id, source_id, timestamp_utc)` |
| 6 | `forecast_revisions` | Forecast revisions (contract section 8c, Option A2 in `docs/forecast_issue_time.md`) | `(location_id, source_id, valid_time_utc, revision)` |
| 7 | `hajj_statistics` | GASTAT season totals (contract section 10); never hourly, never per site | `(season_id, metric_code, geographic_scope)` |
| 8 | `heat_stress_results` | THI of valid historical readings | `weather_id` |
| view | `latest_forecast` | Highest revision per `(location_id, source_id, valid_time_utc)` | — |

`model` is part of `weather_sources`, so `source_id` identifies the source **and** the model. An ERA5-Land value and an ECMWF IFS value for the same site and hour are two rows and never overwrite each other (contract section 6).

## Relationships (8 foreign keys)

| Foreign key | References | Null allowed | Meaning |
|---|---|---|---|
| `weather_readings.location_id` | `locations.location_id` | no | Site of the reading |
| `weather_readings.source_id` | `weather_sources.source_id` | no | Source and model |
| `weather_readings.season_id` | `hajj_seasons.season_id` | yes | Set only when the hour is inside a documented season window (8–13 Dhu al-Hijjah, Riyadh local days) |
| `forecast_revisions.location_id` | `locations.location_id` | no | Site of the forecast |
| `forecast_revisions.source_id` | `weather_sources.source_id` | no | Forecast source and model |
| `ingestion_runs.source_id` | `weather_sources.source_id` | yes | Source collected in the run |
| `hajj_statistics.season_id` | `hajj_seasons.season_id` | no | Season of the statistic; the only allowed join for GASTAT values (contract section 10) |
| `heat_stress_results.weather_id` | `weather_readings.weather_id` | no (and unique) | One THI per historical reading |

Changes from the earlier plan in this file: `forecast_revisions` is the eighth table (instead of `forecast_readings`); `weather_readings.season_id` was added so readings can be grouped by season without date arithmetic.

## Columns

Types are PostgreSQL types. "Contract" names the field in `docs/data_contract.md`.

### `locations`
| Column | Type | Notes |
|---|---|---|
| `location_id` | integer identity | PK |
| `location_key` | varchar(40), unique | `mina`, `muzdalifah`, `arafat` |
| `location_name` | varchar(100), unique | |
| `latitude`, `longitude` | numeric(9,6) | Requested point, WGS84 (not the model grid cell) |
| `point_role` | text | `representative point for weather requests` |
| `coordinate_source`, `coordinate_source_id` | text | For example `GeoNames`, `103915` |
| `source_feature_type` | text | For example `PPL (populated place)` |
| `source_accessed` | date | |

### `weather_sources`
| Column | Type | Notes |
|---|---|---|
| `source_id` | integer identity | PK |
| `source_name` | text | Contract `source`: `open-meteo-historical`, `nasa-power`, `open-meteo-forecast` |
| `model` | text | Contract `model`: `era5_land`, `ecmwf_ifs`, `merra2`, ... |
| `data_type` | text | `historical` or `forecast` (CHECK) |

### `hajj_seasons`
| Column | Type | Notes |
|---|---|---|
| `season_id` | integer identity | PK |
| `season_key` | text, unique | `1444`, `1445`, `1446` |
| `hijri_year` | integer, unique | |
| `gregorian_year` | integer | Year of the season, not the publication year |
| `local_start` | date | 8 Dhu al-Hijjah, Asia/Riyadh |
| `local_end_inclusive` | date | 13 Dhu al-Hijjah, Asia/Riyadh |
| `day_of_arafah` | date | |
| `date_source` | text | Announcement URL and derivation, from `hajj_seasons.py` |

### `ingestion_runs`
| Column | Type | Notes |
|---|---|---|
| `run_id` | text | PK |
| `source_id` | integer | FK, nullable |
| `retrieved_at_utc` | timestamptz | Collection time |
| `status` | text | Default `completed` |
| `raw_files`, `metadata`, `quality_summary` | jsonb | Run log fields of contract section 8d go in `metadata` |
| `created_at` | timestamptz | Default `now()` |

### `weather_readings` (historical only)
| Column | Type | Notes |
|---|---|---|
| `weather_id` | bigint identity | PK |
| `location_id`, `source_id` | integer | FK, not null |
| `season_id` | integer | FK, nullable |
| `dhu_al_hijjah_day` | smallint | 8 to 13 (CHECK), nullable |
| `timestamp_utc` | timestamptz | Contract `timestamp_utc`: valid hour, UTC |
| `temperature_c` | numeric(6,2) | °C, nullable (missing values are never filled) |
| `relative_humidity_pct` | numeric(6,2) | %, nullable |
| `is_valid` | boolean | A valid row must have both values and RH 0–100 (CHECK `chk_valid_weather_reading`) |
| `quality_issues` | text[] | Empty when valid |
| `grid_cell_latitude`, `grid_cell_longitude` | numeric(10,6) | Model grid-cell centre |
| `elevation_used_for_downscaling_m` | numeric(10,2) | Open-Meteo sources |
| `elevation_reported_m` | numeric(10,2) | NASA POWER (contract section 9) |
| `retrieved_at_utc` | timestamptz | Collection time, never an issue time |

### `forecast_revisions`
| Column | Type | Notes |
|---|---|---|
| `forecast_revision_id` | bigint identity | PK |
| `location_id`, `source_id` | integer | FK, not null |
| `valid_time_utc` | timestamptz | Contract `valid_time_utc`: hour the forecast describes |
| `revision` | integer | ≥ 1 |
| `change_type` | text | `first_observation` or `value_changed` |
| `changed_fields` | text[] | |
| `temperature_c`, `relative_humidity_pct` | numeric(6,2) | |
| `value_fingerprint`, `previous_value_fingerprint` | text | SHA-256 of the values only |
| `first_seen_at_utc`, `first_seen_run_id`, `raw_file` | timestamptz, text, text | Provenance |
| `model_run_time_utc` | timestamptz | Always NULL (CHECK): the Forecast API does not report it |

### `hajj_statistics`
| Column | Type | Notes |
|---|---|---|
| `statistic_id` | bigint identity | PK |
| `season_id` | integer | FK, not null |
| `metric_code` | text | `total_pilgrims`, `internal_pilgrims`, `external_pilgrims`, `male_pilgrims`, `female_pilgrims` (CHECK) |
| `metric_value` | bigint | ≥ 0 |
| `unit`, `geographic_scope`, `temporal_scope`, `source`, `data_type` | text | `data_type` must be `seasonal_statistic` |
| `official_source_id` | text | Contract `source_id` (GASTAT document id); renamed because `source_id` is the `weather_sources` FK in this schema |
| `source_url`, `source_title`, `source_kind`, `data_basis`, `verification_status` | text | |
| `publication_date` | date | Nullable |
| `metric_context_sources`, `numeric_presence_sources`, `season_context_sources` | jsonb | Lists of source ids |
| `human_review`, `extraction_method` | text | |
| `retrieved_at_utc` | timestamptz | |

### `heat_stress_results`
| Column | Type | Notes |
|---|---|---|
| `result_id` | bigint identity | PK |
| `weather_id` | bigint, unique | FK to `weather_readings` |
| `thi_value` | numeric(9,3) | THI in °C (`docs/thi_method.md`); only for valid readings |
| `formula_reference` | text | |
| `calculated_at` | timestamptz | Default `now()` |

No risk-level column: no human heat-risk thresholds are adopted (`docs/thi_method.md` section 8).

## Open points

- `ingestion_runs` is not written by any code yet.
- Forecast THI: Member 3 proposes the view `latest_forecast_thi` (`sql/migrations/002_forecast_thi_view.sql` on `feature/processing-cleaning`). It is not part of this branch.
- The questions in `docs/data_contract.md` section 7 are answered by this schema as follows; the team has not confirmed them yet: invalid records are stored with a flag; `model` is a `weather_sources` row; the grid cell is stored on every reading; THI is stored only for valid readings; IFS comparison runs use the same table with their own `source_id`.
