# Heat Stress Analysis at Hajj Sites

**An end-to-end data engineering pipeline for Mina, Muzdalifah, and Arafat**

University project · Umm Al-Qura University · Computer & Networks Engineering · 4-member team

[Architecture](docs/architecture.md) · [Database & ERD](docs/er_diagram.md) · [Data quality](docs/data_quality.md) · [Dashboard guide](docs/dashboard_redesign.md) · [Requirements evidence](docs/requirements_traceability.md)

## Overview

During Hajj, weather conditions can vary by place and hour. This project turns open weather data into a **reproducible, queryable history of temperature, relative humidity, and a Temperature–Humidity Index (THI)** for three Hajj sites.

It combines historical Hajj seasons, periodically collected forecasts, data validation, PostgreSQL storage, scheduled processing, and an interactive Streamlit dashboard.

**Scope:** environmental data analysis, not a medical risk assessment or an operational heat-warning service. Weather values are **model-derived grid-cell estimates**, not on-site sensor readings. THI is **not WBGT**.

## System architecture

```text
Open-Meteo Historical (ERA5-Land) ─┐
Open-Meteo Forecast (ECMWF IFS) ───┼──> Python ingestion + validation
NASA POWER (MERRA-2) ──────────────┤           │
GASTAT seasonal statistics ────────┘           ▼
                                  Raw API responses / revision history
                                              │
                                   Cleaning + normalization
                                              │
                                              ▼
                             PostgreSQL (relational tables + FKs)
                                  │                     │
                             THI computation      forecast revisions
                                  └──────────┬──────────┘
                                             ▼
                               Streamlit analytics dashboard
```

The forecast collector and processing steps run through a Dockerized, interval-based scheduler (default: **60 minutes**). Historical season files are loaded separately through the idempotent CSV loader. Raw files and scheduler logs remain local in `data/`.

## What is implemented

| Capability | Implementation |
|---|---|
| Historical analysis | Three documented Hajj seasons: **1444, 1445, 1446 AH** (2023–2025); 144 hours per site per season |
| Forecast ingestion | Open-Meteo ECMWF IFS; stored forecast revisions preserve changes rather than overwriting history |
| Data engineering | Python collectors, JSON normalization, validation, relational keys, idempotent PostgreSQL loads, THI calculation |
| Automation | Docker Compose with PostgreSQL and an hourly collector/scheduler |
| Interactive BI | Streamlit with Executive Overview, Site Intelligence, Forecast Intelligence, Pipeline & Quality, and Data Explorer |
| Filtering & export | Season, date, location, and value filters; CSV export from Data Explorer |
| Provenance | Source/model identity, collection times, grid-cell metadata, quality and revision information |

### Verified local database snapshot — 12 December 2026

The team tested the dashboard against its local PostgreSQL database; these numbers are a **recorded test snapshot**, not values bundled with a fresh clone or a live public deployment.

| Metric | Rows |
|---|---:|
| Historical weather readings | **1,368** |
| Computed historical THI results | **1,368** |
| Stored forecast revisions | **827** |
| GASTAT seasonal statistics | **15** |

The primary ERA5-Land dataset contains **1,296 records** (3 seasons × 3 sites × 144 hours). The remaining 72 historical records in this snapshot are a **one-day NASA POWER comparison**, not complete multi-season NASA coverage.

A local read-only database audit reported **zero** orphan relationships, duplicate weather identities, missing THI records for valid weather readings, or mismatches in the tested THI recalculations. Dashboard-specific local tests: **52 passed**. See `scripts/dashboard_database_check.py` and `docs/dashboard_redesign.md` for the verification workflow.

**Known limitation:** the scheduler currently writes its execution history to `data/state/scheduler_runs.jsonl`. Although the `ingestion_runs` database table exists, it has **no rows** in the tested snapshot. The dashboard identifies this limitation rather than presenting run history as database-backed.

## Quick start

**Prerequisites:** Docker Desktop with Compose, Python 3.11+, and the project files. Run commands from the repository root. The application uses free, open-source tools and public data APIs.

### 1. Configure the environment

```powershell
git clone https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis.git
cd hajj-heat-stress-analysis
Copy-Item .env.example .env
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Set your local database credentials in `.env`; **never commit secrets**. For the local dashboard, Python must also receive `DATABASE_URL` as an environment variable. PowerShell does not read `.env` automatically. Use your own connection string, pointing to **localhost:5433** for the Compose configuration.

### 2. Start the database and collector

```powershell
docker compose up -d --build
docker compose ps
```

Compose starts PostgreSQL and a containerized forecast collector. **Do not run `docker compose down -v`** unless you intentionally want to delete the PostgreSQL data volume.

### 3. Load historical Hajj seasons and seasonal statistics

These CSV files are generated locally by the ingestion pipeline and are deliberately excluded from Git. Once you have generated them under `data/raw/`, run:

```powershell
.venv\Scripts\python.exe -m src.database.load --weather-csv data\raw\hajj_1444_era5_land_hourly.csv --weather-csv data\raw\hajj_1445_era5_land_hourly.csv --weather-csv data\raw\hajj_1446_era5_land_hourly.csv --gastat-csv data\samples\gastat_hajj_statistics.csv
.venv\Scripts\python.exe -m src.processing.store_thi
```

Alternatively, use the committed, smaller samples for a demonstration. For collector arguments and raw-file generation, see [data collection handoff](docs/data_collection_handoff.md) and [sample inventory](data/samples/README.md). The loader uses UPSERT semantics, so identical data is not duplicated.

### 4. Start the dashboard

In the **PowerShell session that has `DATABASE_URL` set**, run:

```powershell
.venv\Scripts\python.exe -m streamlit run dashboard\app.py
```

Open **http://localhost:8501**. The dashboard reads PostgreSQL; it does not fabricate sample values when the database is unavailable.

### 5. Validate

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m scripts.dashboard_database_check --json-out data\state\db_check_after.json
```

The database checker uses read-only SQL and does not modify records. Tests needing `TEST_DATABASE_URL` must be configured separately. The scheduler can be exercised with `python -m src.processing.scheduler --once` in an appropriately configured environment, but that command **collects and writes data**.

## Dashboard pages

| Page | Purpose |
|---|---|
| **Executive Overview** | Compare seasons, identify peak THI, inspect hourly patterns |
| **Site Intelligence** | Compare Mina, Muzdalifah and Arafat; explore time-of-day patterns and the site map |
| **Forecast Intelligence** | Explore stored forecast hours, revisions, and THI; gaps indicate missing hours |
| **Data Pipeline & Quality** | See data flow, sources, validation checks, database counts, and scheduler status |
| **Data Explorer** | Filter stored historical/forecast rows and export selections as CSV |

## Repository guide

| Location | Contents |
|---|---|
| `src/ingestion/` | API collectors, source metadata, Hajj dates |
| `src/database/`, `sql/` | PostgreSQL schema, migrations, loaders, queries |
| `src/processing/` | Cleaning, THI, forecast loading, scheduler |
| `dashboard/` | Streamlit pages, analysis, charts, database reads |
| `scripts/`, `tests/` | Reproducibility, read-only audit, automated tests |
| `docs/` | Architecture, ERD, data contracts, methodology, provenance, team logs |
| `data/samples/` | Small reproducible examples; **not** a full historical database |
| `data/raw/`, `data/state/` | Local-only downloaded data, runtime state and logs (not committed) |

## Data sources and scientific limitations

- **Open-Meteo ERA5-Land:** primary historical model-derived weather dataset.
- **Open-Meteo ECMWF IFS:** forecasts collected in snapshots; the collection timestamp is **not** the model issue time.
- **NASA POWER MERRA-2:** secondary historical comparison; coarser spatial grid and only partial coverage in the local database snapshot.
- **GASTAT:** official national-level seasonal Hajj statistics; **not hourly or per-site measurements**.

Mina and Muzdalifah may resolve to the same model grid cell. No clinical risk classification is inferred from THI, and these sources cannot establish actual pilgrim exposure. See [THI method](docs/thi_method.md), [sources](docs/data_sources.md), [NASA POWER notes](docs/nasa_power.md), and [GASTAT references](docs/gastat_hajj_statistics.md).

## Course deliverables and collaboration

The repository covers the implemented stages of the data engineering lifecycle. The **engineering report with full code appendix** and the **15-minute group presentation/live demo** are separate final deliverables; they are not claimed complete here.

- [ER diagram and relational design](docs/er_diagram.md)
- [Data contract](docs/data_contract.md)
- [Data quality and validation](docs/data_quality.md)
- [ETL and orchestration](docs/etl_processing.md)
- [Team contributions and commit record](docs/team_contributions.md)
- [Progress log](docs/progress_log.md)

Developed by a **four-member student team**. Team contributions and AI-assisted development are documented rather than hidden.
