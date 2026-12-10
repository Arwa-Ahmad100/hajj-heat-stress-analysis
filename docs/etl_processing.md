# ETL processing, data quality, scheduler and Docker (Member 3)

> **Status:** WRITTEN and TESTED on 2026-12-02. 678 automated tests pass (8 database
> integration tests are skipped without `TEST_DATABASE_URL`). The full pipeline was run live
> in Docker on Member 3's computer on 2026-12-02 (section 7).

This document covers Stage 2 orchestration and Stage 3 (transformation, validation and
historical state update) of the project. Collection is described in
`docs/forecast_collection.md`, `docs/hajj_season_collection.md` and `docs/nasa_power.md`
(Member 1). The schema is in `sql/hajj_schema.sql` and `docs/er_diagram.md` (Member 2).

## 1. Pipeline at a glance

```
Open-Meteo forecast API ──► src/ingestion/open_meteo_forecast.py (Member 1)
                              │ raw JSON: data/raw/   revisions: data/state/forecast_revisions.jsonl
                              ▼
                      src/processing/load_forecasts.py ──► forecast_revisions
                                                              │
                                                              ▼
                                               view latest_forecast_thi (THI, SQL)

Season CSVs (ERA5-Land, NASA POWER) ──► cleaning.py ──► validation.py
                              │                        (Member 3)
                              ▼
                      src/database upsert_weather_readings (Member 2) ──► weather_readings
                                                              │
                                                              ▼
                      src/processing/store_thi.py ──► heat_stress_results (THI, Python)

All three online steps run every hour from src/processing/scheduler.py, inside Docker.
```

| File | Role | Tests |
|---|---|---|
| `src/processing/cleaning.py` | CSV to typed pandas table: types, UTC, missing values, duplicates | `tests/test_transformations.py` |
| `src/processing/validation.py` | Value checks, structural checks, Hijri / Gregorian alignment | `tests/test_transformations.py` |
| `src/processing/calculate_thi.py` | THI formula (Member 1) and `add_thi_column` for tables (Member 3) | `tests/test_thi.py`, `tests/test_transformations.py` |
| `src/processing/store_thi.py` | THI for stored historical readings, idempotent UPSERT | `tests/test_store_thi.py` |
| `src/processing/load_forecasts.py` | Forecast revisions from the JSONL store into PostgreSQL | `tests/test_load_forecasts.py` |
| `sql/migrations/002_forecast_thi_view.sql` | View `latest_forecast_thi` | `tests/test_load_forecasts.py` |
| `src/processing/scheduler.py` | Runs the online steps every hour, run log, restart-safe | `tests/test_scheduler.py` |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore` | PostgreSQL + collector containers | live run, section 7 |

## 2. Extract and flatten

The Open-Meteo and NASA POWER responses are nested JSON (`hourly.time[]`,
`hourly.temperature_2m[]`, ...). Member 1's collectors flatten them into one record per site,
model and hour, and keep the raw response unchanged in `data/raw/` for provenance.
`cleaning.read_weather_csvs` reads those records into one pandas DataFrame. Every column is
read as text first (`dtype=str`, `keep_default_na=False`), so pandas never guesses a type or
turns a value into NaN on its own; each conversion is explicit and counted.

## 3. Transform: cleaning (`cleaning.py`)

| Rule | What happens | Counted in `CleaningReport` |
|---|---|---|
| Text keys | `location_key`, `source`, `model`, `data_type`: spaces removed, lower case | — |
| Timestamps | Parsed to timezone-aware UTC. A time **without an explicit offset** or that cannot be parsed is **rejected**: its hour is ambiguous | `rejected_bad_timestamp` |
| Numbers | `temperature_c`, `relative_humidity_pct` converted to float. Non-numeric text becomes missing and is flagged `wrong type` | `wrong_type_values` |
| Missing values | **Kept and flagged, never filled**: `is_valid = False`, issue `<column>: missing` (CLAUDE.md section 5). No interpolation, no mean, no neighbour value | `missing_values` |
| Exact duplicates | Same key and same values: one copy kept | `exact_duplicates_removed` |
| Conflicting duplicates | Same key `(location_key, source, model, timestamp_utc)`, different values: the **latest collection** (`retrieved_at_utc`) is kept | `conflicting_duplicates_removed` |
| Hand-over | `to_records` turns NaN into `None`, so a missing value is stored as SQL `NULL`, never as `'NaN'` | — |

## 4. Transform: validation (`validation.py`)

Two kinds of problems are handled differently.

**Value problems: flag and keep.** The row stays, `is_valid` becomes `False`, the reason is
added to `quality_issues`, and the value itself is not changed.

| Check | Range | Source |
|---|---|---|
| Relative humidity | 0 to 100 % | definition of RH |
| Air temperature | −89.2 °C to 56.7 °C | WMO World Weather and Climate Extremes Archive, records table of 31 July 2025: highest 56.7 °C (Furnace Creek, 1913), lowest −89.2 °C (Vostok, 1983) |

The temperature range is a plausibility check only (a value never observed on Earth is an
error). It is **not** a heat-risk threshold; no risk categories are used
(`docs/thi_method.md` section 8).

**Structural problems: reject.** The row is removed and counted in `ValidationReport.rejected`,
because it cannot be stored correctly (Member 2's loader refuses the same rows):

- `data_type` is not `historical` (forecasts go to `forecast_revisions`);
- `location_key` is not one of `mina`, `muzdalifah`, `arafat`;
- `hajj_season` or `dhu_al_hijjah_day` disagrees with `timestamp_utc`;
- `timestamp_riyadh` is not the same instant as `timestamp_utc`.

### Hijri and Gregorian dates, and time zones

- Storage is always UTC (`timestamp_utc`). Display uses Asia/Riyadh (UTC+3, no daylight saving).
- The Hajj season and the Dhu al-Hijjah day are **derived from `timestamp_utc`**, using the
  Riyadh calendar date and the verified season dates in `src/ingestion/hajj_seasons.py`
  (Supreme Court announcements and the Umm al-Qura calendar, `docs/model_selection.md`).
  Example: 23:00 UTC on 4 June 2025 is 02:00 on 5 June in Riyadh, which is 9 Dhu al-Hijjah 1446
  (Day of Arafah).
- An hour outside a documented season gets no season, never a guessed one.

## 5. THI

Formula (`docs/thi_method.md`, Giles et al. (1990) form of Thom (1959)):

    THI = Ta − 0.55 × (1 − 0.01 × RH) × (Ta − 14.5)      Ta in °C, RH in %

- **Historical hours:** `store_thi.py` reads every valid row of `weather_readings`, calculates
  THI with the Python function, rounds it half up to 3 decimals (`NUMERIC(9,3)`), and UPSERTs
  one row per `weather_id` into `heat_stress_results`.
- **Forecast hours:** the view `latest_forecast_thi` calculates THI in SQL for the latest
  revision per site, source and hour. A view was chosen because `heat_stress_results`
  references `weather_readings` only, and forecasts are replaced by new revisions; a view is
  always current and stores no copy that could fall behind. No table of Member 2 was changed.
- **Same result in both places:** a test compares the SQL expression with the Python function
  on 272 value pairs (Ta 10–55 °C, RH 0–100 %); all equal to 3 decimals. Python first cuts float noise at 9 decimals,
  so halves such as `21.4625` round up exactly like PostgreSQL `ROUND`.
- THI is calculated **only for valid values**. Invalid or missing readings get no THI.

## 6. Load and historical state update (idempotent)

| Table | Statement | Effect of running twice |
|---|---|---|
| `weather_readings` | `INSERT ... ON CONFLICT (natural key) DO UPDATE ... WHERE values differ` (Member 2) | no change |
| `heat_stress_results` | `INSERT ... ON CONFLICT (weather_id) DO UPDATE ... WHERE thi_value or formula differ`; `calculated_at` changes only when THI changes | no change |
| `heat_stress_results` | THI rows whose reading is no longer valid are removed (derived data only; readings are never deleted) | no change |
| `forecast_revisions` | `INSERT ... ON CONFLICT (location_id, source_id, valid_time_utc, revision) DO NOTHING`: a revision line never changes | no change |

Effect on history: a corrected reading updates its row and its THI; earlier forecast
revisions are kept, and the newest one is what `latest_forecast_thi` shows. Each load runs in
one transaction: an invalid line stops the load and nothing is written.

## 7. Scheduler and Docker

### Schedule

- `python -m src.processing.scheduler` runs immediately, then every
  `COLLECTION_INTERVAL_MINUTES` (default 60, allowed 15–1440) at +5 minutes UTC
  (00:05, 01:05, ...).
- Steps: `collect_forecasts` → `load_forecasts` → `store_thi`. A failed step is recorded and
  the next step still runs. A step that cannot run yet (for example no `DATABASE_URL`) is
  recorded as `skipped` with the reason.
- Runs never overlap; a boundary missed during a long run is skipped.
- Each run appends one JSON line to `data/state/scheduler_runs.jsonl`.
- Rate limits: one run makes 3 forecast and up to 6 metadata requests, far below the free
  Open-Meteo limits (600 per minute, 5,000 per hour, 10,000 per day). The forecast model
  itself updates every 6 hours (`docs/forecast_collection.md`), so most hourly runs write no
  new revision.
- `python -m src.processing.scheduler --once` runs one time and exits (exit code 1 if a step
  failed).

### Restart without duplicates (verified)

Nothing is kept in memory between runs. The revision store (`data/state/`) and the database
survive a restart, and every write is idempotent (section 6). Live check on 2026-12-02:

| Run | `revisions_written` | `identical_to_previous_run` |
|---|---|---|
| 1st, 16:03 UTC | 216 (3 sites × 72 h, first observation) | false |
| 2nd, 16:08 UTC | **0** | true |

### Running with Docker

```bash
cp .env.example .env        # then set POSTGRES_PASSWORD (letters and digits only)
docker compose up -d --build
docker compose ps           # db: healthy, collector: running
docker compose logs -f collector
```

- `db`: `postgres:17`, UTF8. On the first start of an empty volume it runs
  `sql/hajj_schema.sql` and `sql/migrations/002_forecast_thi_view.sql`. Port 5433 on
  `127.0.0.1` only.
- `collector`: image from `Dockerfile` (Python 3.12, non-root user), runs the scheduler.
  `./data` is mounted, so raw files, the revision store and the run log survive restarts.
  `DATABASE_URL` is built from `.env`; no password is written in any committed file.
- One-off historical load (Member 2's command) and THI:

```bash
docker compose run --rm collector python -m src.database.load \
    --weather-csv data/samples/hajj_1446_era5_land_arafah_day_sample.csv \
    --gastat-csv data/samples/gastat_hajj_statistics.csv
docker compose run --rm collector python -m src.processing.store_thi
```

- Stop: `docker compose stop` (data kept). `docker compose down -v` **deletes** the database.

### Live run on 2026-12-02 (Member 3's Mac, Docker Desktop 29.10.1)

| Check | Result |
|---|---|
| `docker compose up -d --build` | `db` healthy, `collector` started |
| First scheduled run | `collect_forecasts`, `load_forecasts`, `store_thi`: all `ok`; next run 17:05 UTC |
| `forecast_revisions` | 216 rows |
| `latest_forecast_thi` | e.g. Arafat, 19:00 Riyadh: 22.70 °C, 74 % → THI 21.527 (checked by hand) |
| Historical load | 72 weather readings, 15 GASTAT statistics |
| `store_thi` | 72 inserted, then idempotent |

## 8. Data quality rules: summary

| Dimension | Rule | Where |
|---|---|---|
| Completeness | Missing values kept as NULL and flagged; no filling | `cleaning.py` |
| Validity | RH 0–100 %, Ta in WMO record range; others flagged | `validation.py`, view |
| Consistency | Season and Dhu al-Hijjah day agree with `timestamp_utc`; Riyadh time = UTC + 3 h | `validation.py` |
| Uniqueness | One row per natural key; duplicates removed and counted | `cleaning.py`, UNIQUE constraints |
| Timeliness | Hourly runs; `retrieved_at_utc` and `first_seen_at_utc` kept | scheduler, collectors |
| Provenance | Raw responses kept; source and model in every row; run log | collectors, scheduler |
| Traceability | Every rejected, flagged or removed row is counted in a report | `CleaningReport`, `ValidationReport`, run log |

## 9. Limits and open points

- `validation.py` is used on season CSVs before loading; Member 2's loader repeats the
  structural checks. The forecast path relies on Member 1's collector checks and the view's
  value checks.
- The temperature range is a world-record range, not a local climate range for Makkah.
- The Giles (1990) reference in `docs/thi_method.md` still needs its full bibliographic
  details (title, journal, pages) from the original publication.
- The Docker bind mount was tested on macOS (Docker Desktop). On Linux the `./data` folder
  must be writable by user id 10001.
