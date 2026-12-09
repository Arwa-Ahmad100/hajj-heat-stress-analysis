# Requirements traceability

This table maps each instructor requirement to the file, test, and demo evidence. A requirement is marked done only when the evidence exists and was executed.

Status values: `NOT STARTED`, `WRITTEN, NOT TESTED`, `TESTED`, `VERIFIED AGAINST SOURCE`.

| # | Requirement (source: Course Project Requirements) | Evidence planned | Status |
|---|---|---|---|
| 1 | Step 1: free API chosen; collector containerized with Docker | `Dockerfile`, `docker-compose.yml`, `docs/data_sources.md` | Free APIs chosen and TESTED live (Open-Meteo Historical and Forecast, NASA POWER; `docs/data_sources.md`). Docker: NOT STARTED |
| 1a | Document update frequency, rate limits, provenance, data quality concerns | `docs/data_sources.md`, `docs/forecast_collection.md`, `docs/nasa_power.md` | Open-Meteo Historical, Open-Meteo Forecast, and NASA POWER documented from the official docs and live responses (2026-12-01): update frequency, limits, provenance, time conventions, quality concerns. GASTAT documented: sources, formats, definitions, discrepancies (`docs/gastat_hajj_statistics.md`) |
| 2 | Step 2: PostgreSQL, at least 3 related tables, foreign keys, ERD | `sql/schema.sql`, `docs/er_diagram.md`, `tests/test_database.py` | NOT STARTED |
| 3 | Step 3: collection every 1 hour or 15 minutes within limits | `src/processing/scheduler.py`, `tests/test_processing.py` | Forecast collector ready for hourly runs; identical reruns write no revisions (`docs/forecast_collection.md`). Scheduler: NOT STARTED |
| 3a | Retries, error handling, logging, avoid repeated requests | `src/ingestion/*`, `ingestion_runs` table | All three collectors: timeout, bounded retry on network/429/5xx, no retry on other 4xx, logging (forecast and NASA POWER); TESTED offline. Forecast revisions are written only on change. `ingestion_runs` table: NOT STARTED |
| 4 | Step 4: cleaning, duplicates, flatten JSON, types and units, validation, FK normalisation, date standardisation | `src/processing/cleaning.py`, `validation.py`, `docs/data_quality.md` | Partly done at ingestion and TESTED: JSON flattened to hourly records, units checked, UTC standardised, missing/fill/invalid values flagged, duplicates detected (`docs/data_quality.md`). Cleaning layer and FK normalisation: NOT STARTED |
| 4a | Idempotent UPSERT; demonstrate revised data updates correctly | `sql/upsert.sql`, `tests/test_database.py` | NOT STARTED |
| 5 | Step 5: Streamlit dashboard reading PostgreSQL; ≥2 live figures; ≥2 filters; updates after new data | `dashboard/app.py`, `dashboard/queries.py`, `tests/test_dashboard.py` | NOT STARTED |
| 6 | Step 6: report with architecture, lifecycle, ERD, quality, provenance, tools, team logs, testing, limitations, references, code appendix | `report/` (to be created), `docs/team_contributions.md` | Partial inputs only: `docs/progress_log.md`, the data-source and limitation docs. Report: NOT STARTED |
| 7 | Step 7: 15-minute presentation and live demo, all members present | `docs/demo_steps.md` | NOT STARTED |
| 1b | Data handoff to Members 2–4: samples, reproducible commands, limitations | `docs/data_collection_handoff.md`, `data/samples/handoff/`, `scripts/ingestion_smoke_test.py`, `scripts/build_handoff_samples.py`, `tests/test_ingestion_smoke_test.py` | TESTED offline (2026-12-09): 96/96 smoke checks, exit 0; 9 pytest tests in the new file. **Local only, not committed.** |
| 1c | Data contract distinguishes historical readings, forecasts, revisions, NASA POWER and GASTAT | `docs/data_contract.md` (v0.6, sections 0, 8–12) | WRITTEN, NOT IMPLEMENTED. PostgreSQL types and keys are proposals (section 11); decisions are open (section 12). |
| T1 | THI: published formula, units stated, source cited, no livestock thresholds, no invented thresholds, limits stated, tested | `docs/thi_method.md`, `src/processing/calculate_thi.py`, `tests/test_thi.py` | TESTED (formula unit tests): 61 passed on 2026-12-01 with Python 3.11.9 (57 in `tests/test_thi.py`, 4 in `tests/test_config.py`). The full local run on 2026-12-09 gives 293 passed (284 committed + 9 uncommitted). Not yet done: full Giles et al. (1990) citation, validation on real collected data, pipeline integration. |
| T2 | Team: every member understands the whole system, cross-review | `docs/team_contributions.md`, PR reviews | NOT STARTED |
