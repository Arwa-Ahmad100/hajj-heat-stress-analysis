# CLAUDE.md — Project context and working rules

Read this file at the start of every session. It is the authoritative project brief for Claude Code and for any agent working in this repository.

## 1. Project

- **Title:** Heat Stress Analysis at Hajj Sites: Mina, Muzdalifah, and Arafat
- **Arabic title:** تحليل الإجهاد الحراري في المشاعر المقدسة: منى ومزدلفة وعرفات
- **Course:** Data Engineering, Umm Al-Qura University. Team of 4 students.
- **Based on:** Instructor Idea #15 (Pilgrim Heat Stress & Crowd Data Analytics in Makkah), with approved scope limits.
- **Scope (do not change without the user's approval):** Mina, Muzdalifah, and Arafat only. Heat stress analysis with THI. Historical weather, modeled current conditions, and forecasts are kept separate. Official Hajj statistics are seasonal aggregates only.
- **Out of scope:** crowd counting or prediction, transport simulation, individual medical risk, real-time crowd density, Masjid al-Haram, Makkah bus terminals.

## 2. Language rules

- Explanations to the user: Arabic.
- Code, identifiers, file names, commit messages, docstrings, report content: English.
- Teach the reasoning behind each step. Do not hand over unexplained code.

## 3. Pipeline (planned)

1. **Ingestion** (`src/ingestion/`): Open-Meteo Historical, Open-Meteo Forecast, NASA POWER, GASTAT files.
2. **Processing** (`src/processing/`): flatten JSON, clean, validate, convert to UTC, calculate THI.
3. **Storage** (`sql/`, `src/database/`): PostgreSQL, UPSERT, foreign keys.
4. **Serving** (`dashboard/`): Streamlit reads stored data only.
5. **Automation:** scheduler and Docker (not yet implemented).

## 4. Status rule (mandatory)

Every component is in one of these states. Never describe a component as working unless it has been executed.

| Status | Meaning |
|---|---|
| `NOT STARTED` | No code or only a placeholder. |
| `WRITTEN, NOT TESTED` | Code exists, no test has run. |
| `TESTED` | A test ran and passed. Name the command and the result. |
| `VERIFIED AGAINST SOURCE` | Checked against a live API response or an official document. Name the source and the date. |

Placeholder files must say `NOT STARTED` at the top. Do not create files that look finished but are not.

## 5. Data rules

- Never invent coordinates, datasets, API fields, endpoints, Hajj dates, or THI thresholds.
- Verify field names, units, and availability against the official documentation or a real response.
- A reachable web page does not prove that a dataset can be retrieved. Test the actual response.
- Do not use livestock THI thresholds for humans.
- Do not state health-risk categories unless they come from a cited scientific source. Until then, report THI values and comparisons only.
- Store timestamps in UTC. Display them in `Asia/Riyadh`.
- Preserve the source, units, and retrieval time for every record.
- Keep **collection time** (`retrieved_at_utc`) separate from **forecast issue time** (`forecast_issue_time_utc` or `model_run_time_utc`). Never fill the issue time with the collection time.
- Do not silently fill missing values. Document every fill method.
- Historical pilgrim totals are not hourly counts.

## 6. Git rules

- Repository: `https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis`
- Local folder: `C:\dataProject\hajj-heat-stress-analysis`
- `main` must stay stable. Work on feature branches.
- Current working branch: `feature/open-meteo-historical` (Phase 1, based on `setup/project-structure`; Phase 0 is in PR #1).
- Before any file change: run `git status` and `git branch`. Report uncommitted or untracked files.
- Never overwrite a file without reading it first. Keep the user's existing content.
- Never delete files without inspecting them and getting approval.
- Never `push`, `force-push`, `merge`, or delete branches without explicit approval from the user.
- Never commit `.env`, passwords, tokens, or credentials.
- Commit messages: short imperative English, for example `Add THI calculation with unit tests`.
- Do not create fake contribution history.
- Every commit or PR must be reviewed by another team member before merging.

## 7. Approval workflow

1. Explain the objective in Arabic.
2. Show the list of files to create or change, with the purpose of each.
3. Wait for approval before writing files to the user's folder.
4. Run the relevant checks and report the actual output, including failures.
5. Show `git status` and the diff. Wait for approval before any commit or push.

## 8. Quality bar

- Each task is done only when: the code exists, it runs, the expected result was checked, the tests pass, limitations are documented, and the team can explain it.
- Tests must be executed. Do not claim a test passed unless it was run.
- Keep dependencies minimal. Document why each library is needed in `requirements.txt`.
- Use `.env.example` for configuration templates. Never commit real secrets.

## 9. Team ownership (technical leadership, not exclusive ownership)

| Member | Area |
|---|---|
| Member 1 (Arwa Ahmed) | Data collection and APIs (`src/ingestion/`, `docs/data_sources.md`) |
| Member 2 | PostgreSQL schema, UPSERT, SQL analysis (`sql/`, `src/database/`) |
| Member 3 | Processing, validation, THI, Docker, scheduler (`src/processing/`, `Dockerfile`, `docker-compose.yml`) |
| Member 4 | Streamlit dashboard and integration (`dashboard/`, `docs/demo_steps.md`) |

Every member must understand the whole system.

## 10. Commands

Only commands that were executed locally are listed. Add others (install, run the collector, start the dashboard) when they are tested.

| Purpose | Command (PowerShell, from the repository root) | Last verified |
|---|---|---|
| Run all tests | `.venv\Scripts\python.exe -m pytest` | 2026-12-01, Python 3.11.9, pytest 9.2.0: 284 passed |
| Collect NASA POWER for one Hajj season (UTC; raw files in `data/raw/nasa_power/`, not committed) | `.venv\Scripts\python.exe -m src.ingestion.nasa_power --site all --season 1446 --report-dir data/samples` | 2026-12-01, live, seasons 1444–1446: 3 sites × 144 hours, exit code 0 |
| Compare NASA POWER with ERA5-Land (needs both season CSVs in `data/raw/`) | `.venv\Scripts\python.exe -m src.processing.cross_source_comparison` | 2026-12-01, exit code 0 |
| Collect and verify GASTAT Hajj statistics (needs internet; documents in `data/raw/gastat/`, not committed) | `.venv\Scripts\python.exe -m src.ingestion.gastat_hajj --report-dir data/samples` | 2026-12-01, live: 6 sources downloaded, 15 of 15 values `metric_context_verified`, quality passed, exit code 0; `--offline` rerun gave the same 15 rows |
| Collect forecasts (ecmwf_ifs, 72 hours from the current UTC hour; raw files in `data/raw/open_meteo_forecast/`, revisions in `data/state/`, neither committed) | `.venv\Scripts\python.exe -m src.ingestion.open_meteo_forecast --site all` | 2026-12-01 07:25 UTC, live: 216 records, exit code 0; 195 unchanged + 21 first observations, 0 changed |
| Collect one Hajj season (ERA5-Land by default; raw files in `data/raw/`, not committed) | `.venv\Scripts\python.exe -m src.ingestion.open_meteo_historical --site all --season 1446 --model era5_land --report-dir data/samples` | 2026-12-01, live, seasons 1444, 1445, 1446: 3 sites × 144 hours each, exit code 0 |
| Collect a UTC date range | `.venv\Scripts\python.exe -m src.ingestion.open_meteo_historical --site all --start YYYY-MM-DD --end YYYY-MM-DD --model era5_land` | 2026-12-01, live: `era5_land` for 1 day returned 24 hours, exit code 0; `ecmwf_ifs` for 2016-09-10 was rejected as all-null, exit code 1 (expected) |
| Build the season summary and the Arafah-day sample | `.venv\Scripts\python.exe -m scripts.summarize_hajj_seasons` | 2026-12-01, exit code 0 |
