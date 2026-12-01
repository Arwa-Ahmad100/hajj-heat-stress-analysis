# Heat Stress Analysis at Hajj Sites: Mina, Muzdalifah, and Arafat

**تحليل الإجهاد الحراري في المشاعر المقدسة: منى ومزدلفة وعرفات**

Data Engineering course project, Umm Al-Qura University. Team of 4 students.

> مشروع هندسة بيانات يجمع بيانات الطقس للمشاعر الثلاثة من مصادر مفتوحة موثقة، ويتحقق من جودتها، ويقارن بين المصادر، تمهيدًا لحساب مؤشر THI وعرضه في لوحة تفاعلية. القيم المستخدمة هي قيم نماذج طقس لخلايا شبكية، وليست قياسات محطات رصد في الموقع.

## 1. Problem and goal

Pilgrims at Mina, Muzdalifah, and Arafat are exposed to high heat during Hajj. The project builds an end-to-end data pipeline that:
- collects historical and forecast weather data;
- validates it and keeps its provenance;
- stores it in PostgreSQL;
- calculates an hourly Temperature-Humidity Index (THI);
- shows comparisons in a Streamlit dashboard.

It supports environmental analysis and heat-safety planning. It is **not** a medical diagnosis system, a crowd-counting system, or an operational crowd-control system.

**Scope:** Mina, Muzdalifah, and Arafat only. Historical data, forecast data, and official Hajj statistics are kept separate. See `CLAUDE.md` section 1.

## 2. Status (2026-12-01)

| Part | Status | Evidence |
|---|---|---|
| Phase 0: repository structure, THI formula | TESTED | `src/processing/calculate_thi.py`, `tests/test_thi.py`, PR #1 |
| Site coordinates | VERIFIED AGAINST SOURCE | `src/ingestion/locations.py`, `docs/data_sources.md` |
| Hajj season dates 1444–1446 AH | VERIFIED AGAINST SOURCE | `src/ingestion/hajj_seasons.py`, `docs/model_selection.md` |
| Open-Meteo historical collector (ERA5-Land) | TESTED, live data collected | `docs/hajj_season_collection.md` |
| Open-Meteo forecast collector and change tracking | TESTED, live data collected | `docs/forecast_collection.md` |
| NASA POWER collector | TESTED, live data collected | `docs/nasa_power.md` |
| NASA POWER vs ERA5-Land comparison | TESTED, run on real data | `docs/nasa_power.md` |
| GASTAT Hajj statistics 1444–1446 (5 seasonal metrics) | TESTED, values verified against official sources | `docs/gastat_hajj_statistics.md` |
| PostgreSQL schema and UPSERT | NOT STARTED | `docs/data_contract.md` has the proposed fields and keys |
| Cleaning and validation layer, THI on real data | NOT STARTED | — |
| Scheduler and Docker | NOT STARTED | — |
| Streamlit dashboard | NOT STARTED | — |

Full requirement mapping: `docs/requirements_traceability.md`. Phase-by-phase history with commits: `docs/progress_log.md`.

## 3. Pipeline

```
Open-Meteo Historical (ERA5-Land) ─┐
Open-Meteo Forecast (ECMWF IFS)  ──┼─► src/ingestion/ ─► data/raw/ (local) + data/samples/ (small, committed)
NASA POWER Hourly (MERRA-2)     ───┤         │  validation, UTC, provenance, quality reports
GASTAT releases and PDFs        ───┘         ▼
                                   src/processing/ ─► cross-source comparison (done), cleaning + THI (planned)
                                             ▼
                                   PostgreSQL (planned) ─► Streamlit dashboard (planned)
```

Details: `docs/architecture.md`.

## 4. Data sources

| Source | Use | Model / product | Grid | Status |
|---|---|---|---|---|
| Open-Meteo Historical API | Hajj seasons 1444–1446 (main historical source) | ERA5-Land | 0.1° (native 9 km) | collected |
| Open-Meteo Forecast API | Recurring forecast collection | ECMWF IFS HRES | 9 km | collected (live runs) |
| NASA POWER Hourly API | Comparison source | MERRA-2 | 0.5° × 0.625° | collected |
| GASTAT (stats.gov.sa) | Seasonal pilgrim totals (context only, not hourly) | official releases and PDFs | season level, all of Saudi Arabia | collected and verified |

Licences and attribution:
- Open-Meteo data: CC BY 4.0.
- NASA POWER: the required reference text is in `docs/nasa_power.md`, section 8.
- OpenStreetMap / Nominatim (used only to check coordinates): ODbL.

Details: `docs/data_sources.md`.

## 5. Setup

Requirements: Python 3.10 or newer (tested with 3.11.9 on Windows). Internet access is needed only for installation and for the collectors.

```powershell
git clone https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis.git
cd hajj-heat-stress-analysis
git switch feature/open-meteo-historical
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`.env` is not needed for the current code. It will be needed for PostgreSQL later; copy it from `.env.example` and never commit it.

## 6. Run

Run every command from the repository root.

**Tests** (offline: no internet, and every HTTP call is mocked):
```powershell
.venv\Scripts\python.exe -m pytest
```

**Collectors** (need internet). Raw responses go to `data/raw/`, which Git ignores:

| Step | Command |
|---|---|
| 1. ERA5-Land, one Hajj season (repeat with `1444` and `1445`) | `.venv\Scripts\python.exe -m src.ingestion.open_meteo_historical --site all --season 1446 --model era5_land --report-dir data/samples` |
| 2. Season summary and Day of Arafah sample (needs step 1 for all three seasons) | `.venv\Scripts\python.exe -m scripts.summarize_hajj_seasons` |
| 3. Forecast, next 72 hours (revision store in `data/state/`) | `.venv\Scripts\python.exe -m src.ingestion.open_meteo_forecast --site all` |
| 4. NASA POWER, one Hajj season (repeat with `1444` and `1445`) | `.venv\Scripts\python.exe -m src.ingestion.nasa_power --site all --season 1446 --report-dir data/samples` |
| 5. NASA POWER vs ERA5-Land (needs steps 1 and 4 for all three seasons) | `.venv\Scripts\python.exe -m src.processing.cross_source_comparison` |
| 6. GASTAT Hajj statistics (download the sources and check the 15 values) | `.venv\Scripts\python.exe -m src.ingestion.gastat_hajj --report-dir data/samples` |

- Steps 2 and 5 work offline once steps 1 and 4 have created the CSV files in `data/raw/`. Steps 1, 2, 4, and 5 overwrite the committed reports in `data/samples/`. To keep those files unchanged, add `--out <folder> --report-dir <folder>` to steps 1 and 4.
- Verified on 2026-12-01: re-collecting season 1446 from both APIs gave values identical to the committed results, and steps 2 and 5 reproduced the committed files exactly.

## 7. Important limitations

- **Modeled grid-cell values, not station measurements.**
  - With ERA5-Land, Mina and Muzdalifah share one grid cell.
  - With NASA POWER, all three sites share one grid cell, so they have identical values.
- **Temporal conventions differ.** ERA5-Land values are instantaneous. NASA POWER does not document whether its hourly values are instants or hourly means. No timestamps have been shifted.
- **The forecast model run time is unknown.** The Forecast API does not report it, so `model_run_time_utc` is null and is never filled from the collection time.
- **Sources disagree.** Season means differ by up to ~1.2 °C, and hourly differences reach 9 °C. Without an independent station, no source is called more accurate.
- **GASTAT figures are seasonal national totals.** They are never split by site or attached to hours; they give context per season only.
- **No heat-risk categories.** None are used until a scientific source is cited (`docs/thi_method.md`).

## 8. Documentation

| File | Content |
|---|---|
| `CLAUDE.md` | Project brief, working rules, verified commands |
| `docs/progress_log.md` | What was done in each phase, with commits, tests, and limits |
| `docs/architecture.md` | Pipeline and status of each layer |
| `docs/data_sources.md` | Sources, coordinates, fields, units, limits, licences |
| `docs/data_contract.md` | Record formats, keys, and proposed UPSERT keys for the database |
| `docs/model_selection.md` | Historical model comparison and Hajj date sources |
| `docs/hajj_season_collection.md` | ERA5-Land collection for 1444–1446 |
| `docs/forecast_collection.md` | Forecast collector, the time fields, change tracking |
| `docs/nasa_power.md` | NASA POWER collection and comparison with ERA5-Land |
| `docs/gastat_hajj_statistics.md` | GASTAT sources, indicators, checks, discrepancies, limits |
| `docs/data_quality.md` | Data quality rules and their status |
| `docs/thi_method.md` | THI formula, sources, limits |
| `docs/forecast_issue_time.md` | Research on forecast run time |
| `docs/er_diagram.md` | Planned tables (not implemented) |
| `docs/requirements_traceability.md` | Course requirements mapped to evidence |
| `docs/team_contributions.md` | Recorded contributions and reviews |
| `docs/demo_steps.md` | Demo plan (not started) |
| `data/samples/README.md` | What each sample file is, its source, and its collection date |

## 9. Repository layout

| Path | Purpose |
|---|---|
| `src/ingestion/` | Collectors, site points, Hajj seasons, HTTP helper |
| `src/processing/` | THI formula, cross-source comparison |
| `src/database/`, `sql/` | PostgreSQL (planned) |
| `dashboard/` | Streamlit (planned) |
| `scripts/` | Reproducible analysis scripts (model comparison, season summary) |
| `tests/` | Offline automated tests |
| `data/samples/` | Small real samples and quality reports (committed) |
| `data/reference/` | Hand-maintained official reference values (GASTAT), each checked against its source |
| `data/raw/`, `data/state/` | Local raw responses and forecast revision store (not committed) |

## 10. Branching and review

- `main` is stable. Setup work goes on `setup/<topic>` branches, and feature work on `feature/<topic>` branches.
- Every branch is merged through a Pull Request after review by another team member.
- Current branches:
  - `setup/project-structure`: Phase 0, PR #1 into `main`.
  - `feature/open-meteo-historical`: Phase 1. It is based on Phase 0, and its PR targets `setup/project-structure`.
- PR #1 must be merged first.
