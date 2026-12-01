# Requirements traceability

This table maps each instructor requirement to the file, test, and demo evidence. A requirement is marked done only when the evidence exists and was executed.

Status values: `NOT STARTED`, `WRITTEN, NOT TESTED`, `TESTED`, `VERIFIED AGAINST SOURCE`.

| # | Requirement (source: Course Project Requirements) | Evidence planned | Status |
|---|---|---|---|
| 1 | Step 1: free API chosen; collector containerized with Docker | `Dockerfile`, `docker-compose.yml`, `docs/data_sources.md` | NOT STARTED |
| 1a | Document update frequency, rate limits, provenance, data quality concerns | `docs/data_sources.md` | Open-Meteo Historical: documented from the official docs, the terms page, and live responses (2026-12-01). Other sources NOT STARTED |
| 2 | Step 2: PostgreSQL, at least 3 related tables, foreign keys, ERD | `sql/schema.sql`, `docs/er_diagram.md`, `tests/test_database.py` | NOT STARTED |
| 3 | Step 3: collection every 1 hour or 15 minutes within limits | `src/processing/scheduler.py`, `tests/test_processing.py` | NOT STARTED |
| 3a | Retries, error handling, logging, avoid repeated requests | `src/ingestion/*`, `ingestion_runs` table | Open-Meteo Historical collector: timeout, retry on network/429/5xx, no retry on other 4xx; TESTED offline (`tests/test_open_meteo_historical.py`). Logging and `ingestion_runs`: NOT STARTED |
| 4 | Step 4: cleaning, duplicates, flatten JSON, types and units, validation, FK normalisation, date standardisation | `src/processing/cleaning.py`, `validation.py`, `docs/data_quality.md` | NOT STARTED |
| 4a | Idempotent UPSERT; demonstrate revised data updates correctly | `sql/upsert.sql`, `tests/test_database.py` | NOT STARTED |
| 5 | Step 5: Streamlit dashboard reading PostgreSQL; ≥2 live figures; ≥2 filters; updates after new data | `dashboard/app.py`, `dashboard/queries.py`, `tests/test_dashboard.py` | NOT STARTED |
| 6 | Step 6: report with architecture, lifecycle, ERD, quality, provenance, tools, team logs, testing, limitations, references, code appendix | `report/` (to be created), `docs/team_contributions.md` | NOT STARTED |
| 7 | Step 7: 15-minute presentation and live demo, all members present | `docs/demo_steps.md` | NOT STARTED |
| T1 | THI: published formula, units stated, source cited, no livestock thresholds, no invented thresholds, limits stated, tested | `docs/thi_method.md`, `src/processing/calculate_thi.py`, `tests/test_thi.py` | TESTED (formula unit tests only): `.venv\Scripts\python.exe -m pytest` → 61 passed (57 in `tests/test_thi.py`, 4 in `tests/test_config.py`), Python 3.11.9, 2026-12-01. Not yet done: full Giles et al. (1990) citation, validation on real collected data, pipeline integration. |
| T2 | Team: every member understands the whole system, cross-review | `docs/team_contributions.md`, PR reviews | NOT STARTED |
