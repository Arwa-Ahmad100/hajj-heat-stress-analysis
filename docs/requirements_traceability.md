# Course Requirements — Evidence and Outstanding Deliverables

**Last reviewed: 12 December 2026.** Evidence is based on merged repository code, the team’s local PostgreSQL audit, and the screenshots of the live Streamlit dashboard. “Locally verified” does **not** mean independently verified by GitHub Actions or deployed publicly.

| Step | Course requirement | Implementation / evidence | Status |
|---|---|---|---|
| **1 — Source and container** | Free source; containerized producer for live API; provenance, frequency and limits | Open-Meteo Historical/Forecast and NASA POWER collectors in `src/ingestion/`; GASTAT historical totals; `Dockerfile`, `docker-compose.yml`; `docs/data_sources.md`, `docs/forecast_collection.md` | **Implemented; collector and Docker used locally** |
| **2 — Database and ERD** | At least 3 related relational tables with FKs and ERD | Eight PostgreSQL tables in `sql/hajj_schema.sql`; `docs/er_diagram.md` and `docs/hajj_erd.png`; `src/database/` loaders | **Implemented and tested locally** |
| **3 — Scheduled ingestion** | 15-minute or hourly collection from source into relational database | `src/processing/scheduler.py`, `docker-compose.yml`: 60-minute default, collector → forecast loader → THI; last local run succeeded, 12 December 2026 | **Implemented; live run observed** |
| **4 — Cleaning, validation, history** | Clean and flatten JSON; FK normalization; quality checks; idempotent inserts/updates | `src/processing/cleaning.py`, `validation.py`; `src/database/loaders.py`, forecast revision history and `store_thi.py`; read-only audit `scripts/dashboard_database_check.py` | **Implemented and locally validated** |
| **5 — Data serving** | Dashboard connected to database, ≥1–2 live figures, ≥2 interactive filters | `dashboard/`: five Streamlit pages, charts and maps; season, dates, sites, value filters; data exports; local PostgreSQL-backed browser demo | **Implemented and observed live** |
| **6 — Report & code appendix** | Comprehensive report covering architecture, four lifecycle stages, ERD, quality/provenance, open-source tools, team logs, **all code, SQL, schemas, API calls in appendix** | Existing technical inputs in `docs/` and repository code; **a consolidated report and code appendix still need to be produced** | **Not yet complete** |
| **7 — 15-minute presentation & live demo** | All 4 members present and can explain end-to-end flow | Demo commands and local UI available; **final slide deck, rehearsed 15-minute four-person live demo and Q&A preparation still needed** | **Not yet complete** |

## Local verification snapshot

On **12 December 2026**, the read-only project database check reported:

- **1,368** rows in `weather_readings` and **1,368** in `heat_stress_results`.
- **827** rows in `forecast_revisions` and **15** rows in `hajj_statistics`.
- Full **144/144** hours of primary ERA5-Land weather/THI coverage **for each site** in **each season**: 1444, 1445 and 1446 AH.
- Zero weather records without location/source, zero THI rows without readings, zero duplicate weather keys, zero valid historical readings missing THI, and zero THI recalculation mismatches at the checker's rounding tolerance.
- The dashboard's Pipeline & Quality page displayed a successful scheduler run and the matching table counts.
- Dashboard-specific local tests: **52 passed**.
- A separate NASA POWER comparison had **72** local PostgreSQL records (one day for three sites); incomplete NASA season coverage is **not** a failure of the primary ERA5-Land dataset.

**Not verified/remaining engineering caveats:**

- `ingestion_runs` had **0 rows**, while actual scheduler runs were logged separately in `data/state/scheduler_runs.jsonl`. Do not claim end-to-end database-backed ingestion telemetry.
- No GitHub CI status checks were configured for the dashboard PR at merge time.
- A fresh clone does not contain local full historical CSVs, the PostgreSQL volume, the `.env` file or local scheduler run logs.
- The three model sites are **not** weather stations, and THI is **not** a clinical risk classification or WBGT.

## Supporting project materials

| Topic | Evidence |
|---|---|
| Architecture | [Architecture](architecture.md) |
| ERD, schema and keys | [ER diagram](er_diagram.md), [SQL schema](../sql/hajj_schema.sql) |
| Data contracts and normalization | [Data contract](data_contract.md), [quality rules](data_quality.md) |
| Source attribution and provenance | [Sources](data_sources.md), [GASTAT](gastat_hajj_statistics.md), [NASA POWER](nasa_power.md) |
| Orchestration and transformations | [ETL and Docker guide](etl_processing.md), [scheduler code](../src/processing/scheduler.py) |
| Dashboard evidence | [Dashboard guide](dashboard_redesign.md), [dashboard code](../dashboard/) |
| Team collaboration | [Contributions](team_contributions.md), [history](progress_log.md) |
| Local audit | [Read-only database check](../scripts/dashboard_database_check.py) |

This is an honest readiness checklist, **not** a substitute for the final engineering report and presentation.
