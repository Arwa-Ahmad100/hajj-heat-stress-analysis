# System Architecture

**Implementation status:** the ingestion, storage, processing, automation, and dashboard layers are implemented and have been exercised locally. The evidence below distinguishes source-code availability from live checks. This page supersedes the original Phase 0 design notes.

## End-to-end data flow

```text
   Open-Meteo Historical (ERA5-Land) ─┐
   Open-Meteo Forecast (ECMWF IFS) ───┤
   NASA POWER (MERRA-2) ──────────────┤
   GASTAT (seasonal statistics) ──────┘
                │
                ▼
    Python collectors and validation
    ├── raw API responses: data/raw/ (local only)
    ├── forecast revisions: data/state/ (local only)
    └── historical season CSV files
                │
                ▼
    PostgreSQL: 8 relational tables and FK constraints
    ├── historical weather readings
    ├── forecast revisions
    ├── official seasonal Hajj statistics
    ├── sources / locations / seasons
    └── THI results (idempotent storage)
                │
                ▼
      Streamlit dashboard (read-only)
      ├── Executive Overview
      ├── Site Intelligence
      ├── Forecast Intelligence
      ├── Data Pipeline & Quality
      └── Data Explorer
```

The **Docker Compose** deployment runs PostgreSQL and a scheduled collector. On its default 60-minute interval, the collector gathers forecasts, loads revisions, and stores THI. Historical Hajj season data are loaded through a separate CLI. See `docker-compose.yml`, `Dockerfile`, `src/processing/scheduler.py`, and `docs/etl_processing.md`.

## Components

| Stage | Location | Implemented responsibilities |
|---|---|---|
| Collection | `src/ingestion/` | Historical and forecast APIs, NASA POWER, GASTAT, source provenance, UTC handling |
| Validation | `src/processing/cleaning.py`, `validation.py` | Flattening, invalid/missing-value rules, data quality |
| Storage | `src/database/`, `sql/` | PostgreSQL relational schema, foreign keys, idempotent loads, SQL quality checks |
| Processing | `src/processing/` | Stored THI, forecast processing, scheduler and logging |
| Orchestration | `docker-compose.yml`, `Dockerfile` | Containerized collector and PostgreSQL, restart-safe persisted storage |
| Serving | `dashboard/` | Read-only interactive Streamlit dashboard and data export |
| Verification | `tests/`, `scripts/dashboard_database_check.py` | Unit tests and read-only PostgreSQL integrity/coverage audit |

## Database

Eight tables and their relationships are documented in [ER diagram and schema](er_diagram.md). Historical values and forecast revisions are deliberately stored separately; the latest-forecast THI view reads the latest stored revision.

In the local test snapshot from **12 December 2026**, PostgreSQL held 1,368 historical weather readings, 1,368 matching THI results, 827 forecast revisions, and 15 GASTAT statistics. The audited primary ERA5-Land collection covers all three documented seasons, 144 hours at each of three sites per season.

These counts are **observations from a local database**, not a guarantee that a fresh clone or any deployed instance contains the data.

## Key design and provenance rules

1. Each weather reading retains a source and model; the site point and source grid-cell coordinates are distinct.
2. Forecast **valid hour** is not the same as collection time; model issue time is not fabricated when unavailable.
3. Historical (modelled) reanalysis, forecast values, and seasonal GASTAT totals are different data kinds and are not conflated.
4. Loader UPSERT operations and revision tracking prevent duplicate logical records across repeated runs.
5. UTC is used for storage and Saudi Arabia time (UTC+3) for display.
6. Streamlit reads PostgreSQL and does not modify its contents.
7. THI is a temperature–humidity indicator **not** WBGT, and no clinical heat-risk categories are claimed.

## Operational limitations

- The `ingestion_runs` table exists but had **zero rows** in the local verified snapshot. The scheduler records successful runs in `data/state/scheduler_runs.jsonl`; database-backed run telemetry remains unimplemented.
- Raw API payloads and downloaded full-season CSV files are not stored in Git. Rebuild them before full historical loading.
- NASA POWER is a coarse-grid comparative source. Its local database snapshot contained only 72 hourly/site records for one day, not the complete three-season comparison.
- Dashboard charts indicate missing forecast hours as gaps instead of interpolating across unavailable observations.

For verified status and remaining course deliverables, use [requirements traceability](requirements_traceability.md), not older milestones described as future work in the original progress notes.
