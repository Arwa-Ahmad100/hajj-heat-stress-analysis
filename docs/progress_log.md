# Progress log

> **Status:** Record of completed work, taken from `git log`. Each phase lists only what was executed and checked. Updated 2026-12-05.

| Phase | Commit(s) | Branch | Tests after the phase |
|---|---|---|---|
| Phase 0: Project setup | `9567084`, `601e1d0` | `setup/project-structure` (PR #1) | 61 passed |
| Task 1.1: Historical collector | `0fa15e4` | `feature/open-meteo-historical` | 102 passed |
| Task 1.2: Model and Hajj dates | `6a8ee25` | same | 102 passed |
| Task 1.3: Historical season collection | `d8dfe70` | same | 133 passed |
| Task 1.4: Forecast collector and change tracking | `706e9d6` | same | 214 passed |
| Task 1.5: NASA POWER and cross-source comparison | `bb764ec` | same | 250 passed |
| Documentation for GitHub | `7db363d` | same | 250 passed |
| Task 1.6: GASTAT Hajj statistics | see `git log` ("feat: add verified GASTAT Hajj seasonal statistics") | same | 284 passed |
| Phase 5: Streamlit dashboard | `c181d51`, `9664868`, `d36d4b6`, `b1419f3`, `47b2d40`, `7d7777b`, `f2e9059` | `feature/dashboard` | 286 passed |

All tests run offline with `.venv\Scripts\python.exe -m pytest` (Python 3.11.9, Windows). Live API calls were made separately, and their results are kept as small samples in `data/samples/` (see `data/samples/README.md`).

Phase 5 tests were run locally on Windows using `python -m pytest` (Python 3.15.2, Streamlit 1.68.0). The dashboard query tests used mocked database connections.

---

## Phase 0: Project setup

- **Goal:** a repository structure, project rules, planned documentation, and a tested THI formula.
- **Main files:**
  - `CLAUDE.md` and `README.md`;
  - `docs/*` (architecture, data sources, THI method, forecast issue time, data quality, ER plan, traceability);
  - `src/config.py` and `src/processing/calculate_thi.py`;
  - `tests/test_thi.py` and `tests/test_config.py`.
- **Done:** THI formula (discomfort-index form, °C) with input validation. Configuration from environment variables.
- **Tests:** 61 passed, using hand-calculated values and an independent exact-fraction check.
- **Commits:** `9567084` (structure), `601e1d0` (documentation synchronised with the verified status).
- **Remaining:** full Giles et al. (1990) citation; THI on real collected data.

## Task 1.1: Historical collector

- **Goal:** verify the site coordinates and a real Open-Meteo Historical response, then build a reusable collector.
- **Main files:**
  - `src/ingestion/locations.py` and `src/ingestion/open_meteo_historical.py`;
  - `tests/test_open_meteo_historical.py`;
  - `docs/data_sources.md` and `docs/data_contract.md`.
- **Done:**
  - Site coordinates from GeoNames, cross-checked with OpenStreetMap. The docs separate landmark, place, and representative points.
  - A collector with timeout, bounded retries (network, 429, 5xx), and checks on units, UTC, and lengths.
  - Missing and invalid values are flagged, never filled.
  - The metadata records the requested point, the grid cell, and the distance between them.
  - A data quality summary.
- **Verification:** live 2-day smoke test (2024-06-01/02, not a Hajj season): 3 sites × 48 hours, 0 missing. Tests: 102 passed.
- **Commit:** `0fa15e4`.
- **Limits:** only one source for Muzdalifah at first (resolved in this task by adding OSM and running a sensitivity check).

## Task 1.2: Model and Hajj dates

- **Goal:** choose a consistent historical model and verify the Hajj season dates.
- **Main files:** `docs/model_selection.md`, `scripts/compare_historical_models.py`, `data/samples/model_comparison_summary.json`.
- **Done:**
  - 45 live requests: 3 seasons × 3 sites × 5 models.
  - `best_match` was identical to `ecmwf_ifs` in 2023–2025. Before 2017 it returned ERA5-Land values but reported the IFS grid cell.
  - Day of Arafah dates came from Saudi Supreme Court announcements, checked against the Umm al-Qura calendar.
  - Team decision: ERA5-Land as the main source, IFS for comparison only.
- **Verification:** sources cited, including Crossref for Hersbach et al. (2020) and the Muñoz-Sabater et al. (2021) article.
- **Commit:** `6a8ee25`.
- **Limits:** SPA announcement pages were read through Saudi Gazette reports. A team member should record the SPA URLs directly.

## Task 1.3: Historical season collection

- **Goal:** collect ERA5-Land for Hajj seasons 1444–1446, aligned to local Hajj days.
- **Main files:**
  - `src/ingestion/hajj_seasons.py` and `src/ingestion/open_meteo_historical.py` (`--model`, `--season`);
  - `tests/test_hajj_seasons.py`;
  - `scripts/summarize_hajj_seasons.py`;
  - `docs/hajj_season_collection.md`.
- **Done:**
  - Local days (Asia/Riyadh) are converted to a UTC window `[start, end)` of 144 hours.
  - A `model` field on every record.
  - A response with all-null values counts as a failure.
- **Verification:**
  - 1,296 records (3 × 3 × 144), all valid, 0 duplicates. Checked again independently from the raw files.
  - Tests: 133 passed.
- **Commit:** `d8dfe70`.
- **Limits:** Mina and Muzdalifah share one ERA5-Land cell.

## Task 1.4: Forecast collector and change tracking

- **Goal:** a reusable forecast collector for repeated collection, with change tracking.
- **Main files:**
  - `src/ingestion/open_meteo_forecast.py`, `src/ingestion/forecast_revisions.py`, `src/ingestion/http_client.py`;
  - tests for each;
  - `docs/forecast_collection.md`.
- **Done:**
  - `forecast_hours=72`, starting at the current UTC hour.
  - `valid_time_utc`, `retrieved_at_utc`, and `model_run_time_utc` are kept separate. The run time is always null.
  - `time_relation` labels each hour as past, current, or future.
  - Append-only JSONL revisions:
    - `first_observation` vs `value_changed`, with value fingerprints that exclude the retrieval time;
    - safe after an interrupted write;
    - reruns are idempotent.
- **Verification:**
  - Live runs: an identical rerun wrote 0 revisions; a run with the window moved gave 195 unchanged and 21 first observations.
  - Changed values were tested with synthetic data only.
  - Tests: 214 passed.
- **Commit:** `706e9d6`.
- **Limits:** no real forecast change observed yet. No model run time (the Single Runs API is an optional extension).

## Task 1.5: NASA POWER and cross-source comparison

- **Goal:** a second historical source for the same seasons, and a scientific comparison with ERA5-Land.
- **Main files:**
  - `src/ingestion/nasa_power.py` and `src/processing/cross_source_comparison.py`;
  - `tests/test_nasa_power.py` and `tests/test_cross_source_comparison.py`;
  - `docs/nasa_power.md`.
- **Done:**
  - Always `time-standard=UTC`; the API defaults to LST.
  - Fill value −999 is flagged, never replaced.
  - Duplicate JSON keys are detected.
  - The comparison uses the same published UTC hour and reports bias, MAE, RMSE, and a −1/0/+1 h shift sensitivity.
- **Verification:**
  - 1,296 POWER records, all valid. All 9 season–site pairs matched 144 of 144 hours.
  - The MERRA-2 File Specification was read for the time conventions.
  - Tests: 250 passed.
- **Commit:** `bb764ec`.
- **Limits:**
  - POWER has one grid cell for all three sites.
  - POWER's hourly time representation is undocumented, so no data was shifted.
  - There is no independent station, so no accuracy claim is made.

## Task 1.6: GASTAT Hajj statistics

- **Goal:** official seasonal Hajj statistics for 1444–1446 as context, kept separate from the hourly weather data.
- **Main files:**
  - `src/ingestion/gastat_hajj.py` and `data/reference/gastat_hajj_official_values.csv`;
  - `tests/test_gastat_hajj.py`;
  - `docs/gastat_hajj_statistics.md`.
- **Done:**
  - Six official sources were identified, including the Arabic 1444 publication. There is no XLSX, CSV, or API.
  - 5 metrics are collected: total, internal, external, male, and female pilgrims.
  - The sources are downloaded again and saved with their SHA-256.
  - Each value is checked on three levels: numeric presence, season marker, and a metric label phrase specific to each source.
  - Quality checks include internal + external = total and male + female = total.
  - Output is idempotent.
- **Verification:**
  - 15 of 15 values are `metric_context_verified`.
  - 60 swapped-value checks on the real documents gave 0 false matches.
  - Both identities hold in all three seasons.
  - Tests: 284 passed.
- **Commit:** `feat: add verified GASTAT Hajj seasonal statistics`.
- **Limits:**
  - The values are kept by hand in the reference table.
  - The Arabic 1444 PDF and the 1446 report confirm the numbers but not all the labels.
  - Source discrepancies are documented: the 1445 sea arrivals, and a typing error in the 1446 release body.


## Phase 5: Streamlit dashboard

- **Goal:** Build an interactive dashboard for historical and forecast weather analysis across Mina, Muzdalifah, and Arafat, with PostgreSQL integration and automatic data refresh.
- **Main files:**
  - `dashboard/app.py`;
  - `dashboard/queries.py`;
  - `tests/test_dashboard.py`;
  - `requirements.txt`.
- **Done:**
  - Interactive Streamlit dashboard.
  - Historical ERA5-Land and ECMWF IFS forecast visualization.
  - Temperature, relative humidity, historical THI, and forecast THI visualization.
  - Single-site analysis and multi-site comparison.
  - Data source, data type, location, and date range filters.
  - Summary metrics, interactive charts, and weather data tables.
  - Manual refresh and automatic refresh with configurable intervals of 15, 30, and 60 seconds.
  - Timestamps displayed in Saudi Arabia time (Asia/Riyadh).
  - Read-only PostgreSQL queries for historical weather and latest forecast revisions.
  - Integration with Member 3's `latest_forecast_thi` database view.
  - Display of forecast revision numbers and updated THI values.
  - Handling of missing data and unavailable database connections.
  - Streamlit dependency added to `requirements.txt`.
  - Clear distinction between saved sample data and database data.
- **Verification (2026-12-04 to 2026-12-05):**
  - Dashboard features manually tested using saved sample data and PostgreSQL.
  - Local PostgreSQL 17 connection successfully established.
  - Database schema and forecast THI view initialized using the database and processing components developed by Members 2 and 3.
  - Loaded 72 historical sample records, with 24 records per site.
  - Successfully calculated and stored THI for all 72 historical records using Member 3's processing module.
  - Collected and loaded 216 valid forecast records on 2026-12-04.
  - Collected another 216 valid forecast records on 2026-12-05, including 51 first observations and 165 changed forecasts.
  - No missing values, invalid values, or duplicate keys were reported in the second collection.
  - Forecast loader processed 432 revision records: 216 inserted and 216 already present.
  - Dashboard successfully displayed updated forecasts, THI values, and forecast revision 2.
  - The available forecast date range extended to 2026-12-08.
  - Historical and forecast single-site analysis and multi-site comparison verified.
  - Manual and automatic dashboard refresh functionality tested.
  - Dashboard query unit tests updated to verify forecast THI retrieval: 2 passed in 4.48 seconds.
  - Full local test suite: 286 passed in 3.09 seconds.
  - Environment: Windows, Python 3.15.2, Streamlit 1.68.0, PostgreSQL 17, and psycopg.
- **Commits:**
  - `c181d51`: Initial dashboard and database queries.
  - `9664868`: Dashboard query unit tests.
  - `d36d4b6`: PostgreSQL integration code and manual refresh.
  - `b1419f3`: Historical and forecast visualization.
  - `47b2d40`: Configurable automatic refresh.
  - `7d7777b`: Multi-site comparison.
  - `f2e9059`: Streamlit dependency.
  - `9e7b918`: Forecast THI integration, PostgreSQL verification, and updated dashboard tests.
- **Limits:**
  - Historical technical samples do not represent actual Hajj-season data.
  - Saved forecast samples are not live forecasts.
  - Mina and Muzdalifah share the same ERA5-Land grid cell.
  - Local integration was tested using native PostgreSQL rather than Docker.
  - Database and processing components were temporarily extracted from team branches without merging them into the dashboard branch.
  - Updated database records were successfully displayed, but automatic display of newly inserted records without user interaction requires separate verification.
- **Remaining:** Final team branch integration, independent automatic data refresh verification, peer review, and final demo.

---

## Not started yet

- PostgreSQL schema and UPSERT (Member 2).
- Cleaning and validation layer, and THI on real data (Member 3).
- Scheduler and Docker (Member 3).
- Report and demo.

## Pending integration and verification

- Final integration of the database, processing, and dashboard branches.
- Independent verification of automatic dashboard refresh after new database records are inserted, without user interaction (Member 4).
- Docker-based integration and scheduler verification with the complete team project.
- Team-member peer review.
- Final report and live demo.

### Dashboard Integration Verification – 2026-12-08

- Successfully verified the Streamlit dashboard connection to the local PostgreSQL database.
- Collected 216 new forecast records for Mina, Muzdalifah, and Arafat.
- All 216 records passed data quality validation, with no missing values, invalid values, or duplicate keys.
- Successfully inserted 216 new forecast records into PostgreSQL, bringing the total stored forecast revisions to 648.
- Verified that the dashboard displayed the newly available forecast data through December 11, 2026.
- Verified that the automatic periodic refresh updated the dashboard without manual interaction.
- Automatic ingestion-to-dashboard refresh during an active refresh cycle remains to be independently verified.

**Environment:** Local PostgreSQL 17 and Streamlit.