# Heat Stress Analysis at Hajj Sites: Mina, Muzdalifah, and Arafat

**تحليل الإجهاد الحراري في المشاعر المقدسة: منى ومزدلفة وعرفات**

Data Engineering course project, Umm Al-Qura University. Team of 4.

## What the project does

The project collects weather data for the three Hajj sites from open, documented sources. It checks the data, keeps where each value came from, stores it in PostgreSQL (planned), calculates an hourly Temperature-Humidity Index (THI, planned), and shows the results in a Streamlit dashboard (planned).

**Important:** every weather value here is a **model value for a grid cell**, not a measurement from a station at the site. The project supports environmental analysis and heat-safety planning. It is not a medical, crowd-counting, or crowd-control system.

## Status (2026-12-09)

| Part | Status |
|---|---|
| Site coordinates and Hajj season dates 1444–1446 | Verified against sources |
| Collectors: ERA5-Land, ECMWF IFS forecast, NASA POWER | Tested offline; live samples collected on 2026-12-01 |
| GASTAT seasonal statistics (5 metrics × 3 seasons) | Checked against the official releases (`docs/gastat_hajj_statistics.md`) |
| THI formula | Unit tested |
| Repository | Phase 0 (PR #1) and Phase 1 (PR #2) merged into `main`. PRs #3 (Database), #4 (Processing) and #5 (Dashboard) are open and not reviewed here. |
| Data handoff for Members 2–4 (Task 1.7) | Ready locally, **not committed yet**. Windows run pending. |
| PostgreSQL schema and UPSERT | Not started (Member 2) |
| Cleaning layer and THI on real data | Not started (Member 3) |
| Scheduler and Docker | Not started (Member 3) |
| Streamlit dashboard | Not started (Member 4) |

**Evidence (2026-12-09, offline):** `python -m pytest` passes 293 tests in the working tree. Of these, 284 are in the committed history up to Task 1.6 (commit `8da6e4d`), and 9 are in the Task 1.7 smoke-test file, which is not committed yet. This run was on a Linux copy; the Windows run with Python 3.11.9 is pending. `python -m scripts.ingestion_smoke_test` passes 96 of 96 checks. The smoke check tests the collector outputs only, not PostgreSQL.

Requirement-by-requirement evidence: `docs/requirements_traceability.md`. Phase history: `docs/progress_log.md`.

## Data sources

| Source | Used for | Product | Grid | Kind |
|---|---|---|---|---|
| Open-Meteo Historical API | Hajj seasons 1444–1446 (primary) | ECMWF ERA5-Land (reanalysis) | 0.1° | Historical, model-derived |
| Open-Meteo Forecast API | 72-hour forecast snapshots | ECMWF IFS HRES | 9 km | Forecast, model-derived |
| NASA POWER Hourly API | Comparison with ERA5-Land | MERRA-2 | 0.5° × 0.625° (inferred) | Historical, model-derived |
| GASTAT releases | Seasonal national totals | Official statistics | Whole Saudi Arabia | Context only, never hourly |

Licences: Open-Meteo data under CC BY 4.0. NASA POWER attribution: `docs/nasa_power.md`, section 8. OpenStreetMap / Nominatim (used only to check coordinates): ODbL.

## Where to read first

| If you want to know | Read |
|---|---|
| What the data files contain, and how to use them | `docs/data_collection_handoff.md` |
| Record formats, keys, and types (historical, forecast, revisions, NASA POWER, GASTAT) | `docs/data_contract.md` |
| Quality rules and their status | `docs/data_quality.md` |
| Sample files and how they were made | `data/samples/README.md` |
| Architecture | `docs/architecture.md` |
| Limitations of the THI method | `docs/thi_method.md` |

## Repository layout

| Path | Content |
|---|---|
| `src/ingestion/` | Collectors, site points, Hajj season dates |
| `src/processing/` | THI formula and the cross-source comparison |
| `scripts/` | Reproducible scripts: smoke test, handoff samples, season summary |
| `tests/` | Offline tests (every HTTP call is mocked) |
| `data/samples/` | Small real samples and quality reports (committed) |
| `data/samples/handoff/` | Handoff files for Members 2–4 |
| `data/reference/` | GASTAT values, checked by hand against their sources |
| `data/raw/`, `data/state/` | Local raw responses and the forecast revision store (not committed) |
| `docs/` | Documentation |
| `sql/`, `dashboard/`, `src/database/` | Reserved for Members 2 and 4 (empty now) |

## Setup

Requirements: Python 3.10 or newer (tested with 3.11.9 on Windows). Internet access is needed only for the collectors.

```powershell
git clone https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis.git
cd hajj-heat-stress-analysis
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`.env` is not needed yet. It will be needed for PostgreSQL. Copy it from `.env.example` and never commit it.

## Run

Run every command from the repository root.

| Step | Command | Needs internet |
|---|---|---|
| Tests | `.venv\Scripts\python.exe -m pytest` | No |
| Smoke check (expects `"passed": true`, 96 checks) | `.venv\Scripts\python.exe -m scripts.ingestion_smoke_test` | No |
| ERA5-Land, one season | `.venv\Scripts\python.exe -m src.ingestion.open_meteo_historical --site all --season 1446 --model era5_land --report-dir data/samples` | Yes |
| NASA POWER, one season | `.venv\Scripts\python.exe -m src.ingestion.nasa_power --site all --season 1446 --report-dir data/samples` | Yes |
| Forecast, next 72 hours | `.venv\Scripts\python.exe -m src.ingestion.open_meteo_forecast --site all` | Yes |
| GASTAT statistics | `.venv\Scripts\python.exe -m src.ingestion.gastat_hajj --report-dir data/samples` | Yes |
| NASA POWER vs ERA5-Land | `.venv\Scripts\python.exe -m src.processing.cross_source_comparison` | No, after the two season steps |
| Handoff samples | `.venv\Scripts\python.exe -m scripts.build_handoff_samples` | No |

Repeat the season steps with `1444` and `1445` for the other seasons. Steps that write to `data/samples/` overwrite the committed reports. Add `--out <folder> --report-dir <folder>` to keep them unchanged.

## Known limitations

- **Model values, not station measurements.** Mina and Muzdalifah share one ERA5-Land grid cell. All three NASA POWER sites share one cell, so their values are identical.
- **Time conventions differ.** ERA5-Land values are instantaneous. The NASA POWER time convention is not documented. No timestamps were shifted.
- **Forecast model run time is unknown.** The Forecast API does not report it, so `model_run_time_utc` is stored as null. It is never filled from the collection time.
- **Sources disagree.** Season means differ by up to about 1.2 °C, and hourly differences reach 9 °C. Without an independent station, no source is called more accurate.
- **GASTAT values are national seasonal totals.** They are never split by site or joined to hours.
- **`best_match` is labelled `TEST_ONLY / MODEL_COMPARISON_ONLY`.** It is used for testing and model comparison only, and it is not loaded into the season tables. The historical season analysis uses ERA5-Land.
- **No heat-risk categories.** None are used until a scientific source is cited (`docs/thi_method.md`).

## Team and review

- **Member 1 (Arwa Ahmed):** Data collection and APIs. The commits and tasks are listed in `docs/team_contributions.md`.
- **Members 2–4:** open pull requests #3 (Database), #4 (Processing), and #5 (Dashboard). They are not reviewed or changed in this document.
- **AI assistance:** Claude Code (an AI coding assistant) helped with development. Details are in `docs/team_contributions.md`, section 1.3.
- **Branches:** `setup/<topic>` and `feature/<topic>`. Each branch is merged through a pull request after review by another team member (`CLAUDE.md`, section 6). `main` must stay stable.
