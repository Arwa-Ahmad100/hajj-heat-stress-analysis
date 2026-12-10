# Progress log

> **Status:** Record of completed work. Each phase lists only what was executed and checked. Commit hashes come from `git log`. Updated 2026-12-10 (Task 1.7 committed as `c982fa0`; PR #6 and PR #7 merged into `main`).

| Phase | Commit(s) | Branch | Tests after the phase |
|---|---|---|---|
| Phase 0: Project setup | `9567084`, `601e1d0` | `setup/project-structure` (PR #1, merged) | 61 passed |
| Task 1.1: Historical collector | `0fa15e4` | `feature/open-meteo-historical` | 102 passed |
| Task 1.2: Model and Hajj dates | `6a8ee25` | same | 102 passed |
| Task 1.3: Historical season collection | `d8dfe70` | same | 133 passed |
| Task 1.4: Forecast collector and change tracking | `706e9d6` | same | 214 passed |
| Task 1.5: NASA POWER and cross-source comparison | `bb764ec` | same | 250 passed |
| Documentation for GitHub | `7db363d` | same | 250 passed |
| Task 1.6: GASTAT Hajj statistics | `8da6e4d` ("feat: add verified GASTAT Hajj seasonal statistics") | same | 284 passed |
| Member 3: processing, scheduler and Docker | `04a6e13`, `efd1df9`, `7facd6b`, `b0e6637`, `7da119c`, `5db69eb`, plus the ETL documentation commit | `feature/processing-cleaning` | 678 passed, 8 skipped, on the branch before its integration with `main` (not validation of the integrated code) |
| Task 1.7: handoff package and documentation | `c982fa0` (pushed to `feature/task-1-7-handoff`) | `feature/task-1-7-handoff`; PR #6 merged into `main` | 293 passed on Windows 10/11, Python 3.11.9 (284 through Task 1.6 + 9 added in Task 1.7) |

The Phase 1 branch `feature/open-meteo-historical` was merged into `main` through PR #2 (merged on GitHub). Phase 0 was merged through PR #1 (merged on GitHub). PR #6 (Task 1.7) and PR #7 (integration of Member 3's processing branch with `main`) are merged into `main`. Open pull requests from other members, #3 (Database), #4 (Processing), and #5 (Dashboard), are not reviewed in this log.

The tests in the table are offline (`.venv\Scripts\python.exe -m pytest`). The counts for Phases 0–1 were recorded on Windows with Python 3.11.9. The 293 count for Task 1.7 was run on Windows 10/11 with Python 3.11.9 by the project owner in PowerShell: 293 passed, 0 failed. Live API calls were made separately, and their results are kept as small samples in `data/samples/` (see `data/samples/README.md`).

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
- **Commit:** `8da6e4d` ("feat: add verified GASTAT Hajj seasonal statistics").
- **Limits:**
  - The values are kept by hand in the reference table.
  - The Arabic 1444 PDF and the 1446 report confirm the numbers but not all the labels.
  - Source discrepancies are documented: the 1445 sea arrivals, and a typing error in the 1446 release body.

## Member 3: processing, scheduler and Docker (2026-12-02)

- **Goal:** Stage 3 transformation and validation, THI in the database, hourly orchestration, containers.
- **Main files:** `src/processing/cleaning.py`, `validation.py`, `store_thi.py`, `load_forecasts.py`, `scheduler.py`; `sql/migrations/002_forecast_thi_view.sql`; `Dockerfile`, `docker-compose.yml`; `docs/etl_processing.md`.
- **Done:**
  - Cleaning with pandas: explicit types, UTC, missing values flagged and never filled, duplicates removed and counted.
  - Validation: RH 0–100 %, WMO temperature record range, season and Dhu al-Hijjah day derived from UTC.
  - THI stored for historical hours (`heat_stress_results`) and shown for forecasts (view `latest_forecast_thi`), same 3-decimal result in Python and SQL.
  - Forecast revisions loaded into `forecast_revisions` (the loader Member 2's code listed as not written).
  - Hourly scheduler with run log, step isolation and safe stop; PostgreSQL and collector in Docker.
- **Verification:** 678 tests passed, 8 skipped. Live Docker run: 216 forecast hours loaded, second collection wrote 0 revisions, 72 THI values stored.
- **Commits:** `04a6e13`, `efd1df9`, `b0e6637`, `7da119c`, `5db69eb`, and the documentation commit.
- **Limits:** see `docs/etl_processing.md` section 9.
- **Scope of these results:** they were produced on `feature/processing-cleaning` before its integration with `main`. They do not validate the integrated code; the integrated code needs its own test run.

## Task 1.7: Handoff package and documentation (committed as `c982fa0`)

- **Goal:** make the data collection layer usable by Members 2–4: handoff samples, a data contract, and reproducible offline checks.
- **Status:** committed as `c982fa0` on branch `feature/task-1-7-handoff` and pushed to GitHub. **PR #6 is merged into `main`.**
- **Main files:**
  - new: `docs/data_collection_handoff.md`, `scripts/ingestion_smoke_test.py`, `tests/test_ingestion_smoke_test.py`, `scripts/build_handoff_samples.py`, `data/samples/handoff/`;
  - changed: `src/ingestion/open_meteo_forecast.py` and `tests/test_open_meteo_forecast.py` (raw file paths written with forward slashes);
  - documentation: `docs/data_contract.md` (v0.6), `README.md`, `data/samples/README.md`, `requirements.txt` comments, `docs/team_contributions.md`, `docs/requirements_traceability.md`, `docs/data_quality.md`, `docs/er_diagram.md`.
- **Done:**
  - The reference registry (`reference_sources.csv`) has a `usage` column. `best_match` is labelled `TEST_ONLY / MODEL_COMPARISON_ONLY`. It is kept, and it must not be loaded automatically into the season tables.
  - The data contract separates historical readings, NASA POWER, forecasts, forecast revisions and GASTAT, and gives PostgreSQL type proposals (section 11) and open decisions (section 12).
  - The handoff document was checked against the code: CLI flags, raw paths, and the counts printed by the smoke test.
- **Verification (2026-12-09, offline):**
  - `python -m pytest` on Windows 10/11, Python 3.11.9: 293 passed, 0 failed (run by the project owner in PowerShell). 9 of these are in the smoke-test file added in `c982fa0`.
  - `python -m scripts.ingestion_smoke_test`: 96 of 96 checks, exit code 0.
  - `python -m scripts.build_handoff_samples`: the other handoff files match the committed samples, apart from CRLF line endings. The registry changed on purpose (new `usage` column).
- **Limits:**
  - No live API call in this task. The forecast issue-time probe is still pending.
  - No database. The smoke test does not test PostgreSQL: it checks the collector outputs only.
  - The smoke test's `weather_sources` count is 4. It includes a GASTAT entry, not `best_match` (decision 12.11).
  - The `docs/` team and requirements tables were updated to match this state.

---

## Not started yet

- Streamlit dashboard (Member 4).
- Report and demo.
