# hajj-heat-stress-analysis

Data Engineering project to analyze heat stress at Mina, Muzdalifah, and Arafat during Hajj.

> **Status:** Phase 0 (repository structure). Data collection, database, processing, and dashboard are not implemented yet. See `docs/requirements_traceability.md` for the status of each requirement.

## Purpose

The system collects historical and updated weather data and official Hajj statistics, stores them in PostgreSQL, calculates an hourly Temperature-Humidity Index (THI), and presents the results in a Streamlit dashboard. It supports environmental analysis and heat safety planning.

It is **not** a medical diagnosis system, a crowd-counting system, or an operational crowd-control system.

## Repository layout

| Path | Purpose |
|---|---|
| `src/ingestion/` | API collectors (Open-Meteo, NASA POWER, GASTAT) |
| `src/processing/` | Cleaning, validation, THI calculation, scheduler |
| `src/database/` | Database connection and loading (UPSERT) |
| `sql/` | Schema, UPSERT, and analysis SQL |
| `dashboard/` | Streamlit application |
| `tests/` | Automated tests |
| `docs/` | Architecture, data sources, THI method, quality rules, traceability |
| `data/samples/` | Small, labeled sample files (committed) |
| `data/raw/` | Full API responses (not committed) |
| `CLAUDE.md` | Project brief and working rules |

## Setup (Phase 0)

Requires Python 3.10 or newer.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Run the tests:

```powershell
python -m pytest
```

Docker, PostgreSQL, and the dashboard commands will be added when those phases are implemented.

## Configuration

Copy `.env.example` to `.env` and fill in local values. Never commit `.env`.

## Data sources

See `docs/data_sources.md`. A source is considered operational only after a real response has been checked.

## Branching

- `main` is stable.
- Repository setup and structure work happens on `setup/<topic>` branches (for example `setup/project-structure`).
- Feature work happens on `feature/<topic>` branches.
- Every branch is merged into `main` through a Pull Request after review by another team member.



