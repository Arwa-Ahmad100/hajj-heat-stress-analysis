# Team contributions

> **Status:** Updated 2026-12-10. This file records only what can be checked in Git or on GitHub. Items marked "to verify" need a check with `git log` before the report is written (commit authors and the `Co-Authored-By` trailers).

## 1. Member 1 (Arwa Ahmed): Data collection and APIs

Member 1 is responsible for **Data Collection & APIs**: the collectors for Open-Meteo historical (ERA5-Land), Open-Meteo forecast (ECMWF IFS), NASA POWER (MERRA-2), GASTAT seasonal statistics, the Hajj season dates, the shared Phase 0 setup, and the handoff package for Members 2–4.

### 1.1 Team overview

| Member | Area | Commits | Branches | Pull requests | Reviews given | Reviews received |
|---|---|---|---|---|---|---|
| Member 1 (Arwa Ahmed) | Data collection and APIs | `9567084`, `601e1d0`, `0fa15e4`, `6a8ee25`, `d8dfe70`, `706e9d6`, `bb764ec`, `8da6e4d`, `7db363d`, `c982fa0` | `setup/project-structure`, `feature/open-meteo-historical`, `feature/task-1-7-handoff` | PR #1 (Phase 0, merged), PR #2 (Phase 1, merged), PR #6 (Task 1.7, merged) | none recorded | none recorded |
| Member 2 | Database and SQL | `0cde8e9`, `239cf05` | `member2-database-sql` | [PR #3](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/3) (open, pending review) | none recorded | none recorded |
| Member 3 | Processing, Docker, scheduler, THI | `04a6e13`, `efd1df9`, `7facd6b` (merge of Member 2's branch), `b0e6637`, `7da119c`, `5db69eb`, plus the ETL documentation commit (hash not recorded in this file) | `feature/processing-cleaning` (named in Member 2's notes) | [PR #4](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/4) (open, not reviewed here) | none recorded | none recorded |
| Member 4 | Dashboard and integration | none recorded in this file | none recorded | [PR #5](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/5) (open, not reviewed here) | none recorded | none recorded |

Notes:
- `src/processing/calculate_thi.py` and `src/processing/cross_source_comparison.py` were written by Member 1 (Phase 0 and Task 1.5), so they sit in Member 3's area. Member 3 reviewed `calculate_thi.py` and took it over on 2026-12-02: the formula was kept unchanged, and `add_thi_column` was added (`efd1df9`). `cross_source_comparison.py` is not yet reviewed by Member 3.
- `docs/data_contract.md` proposed keys and types for the database. Member 2 accepted the keys (see Member 2 notes), and the schema is in `sql/hajj_schema.sql`.

### 1.2 Task log (Member 1)

| Task | Commit | Branch | What it contains |
|---|---|---|---|
| Phase 0: setup | `9567084`, `601e1d0` | `setup/project-structure` | Repository structure, documentation, THI formula with tests |
| Task 1.1: historical collector | `0fa15e4` | `feature/open-meteo-historical` | Open-Meteo historical collector, site coordinates |
| Task 1.2: model and Hajj dates | `6a8ee25` | same | Model comparison (`docs/model_selection.md`), Hajj date check |
| Task 1.3: Hajj season collection | `d8dfe70` | same | ERA5-Land for seasons 1444–1446 |
| Task 1.4: forecast collector | `706e9d6` | same | Forecast collector and revision store |
| Task 1.5: NASA POWER | `bb764ec` | same | NASA POWER collector and cross-source comparison |
| Task 1.6: GASTAT statistics | `8da6e4d` ("feat: add verified GASTAT Hajj seasonal statistics") | same | Official seasonal values, source checks |
| Documentation for GitHub | `7db363d` | same | Documentation update |
| Task 1.7: handoff package | `c982fa0` | `feature/task-1-7-handoff` | Handoff document, data contract v0.6, smoke test, handoff samples |

Authors of these commits: **to verify** with `git log --format="%h %an <%ae> %s"`. This has not been checked in these docs.

### 1.3 Pull requests and reviews

| Pull request | Content | State (2026-12-10) | Reviews |
|---|---|---|---|
| PR #1 | Phase 0 | merged into `main` | none recorded |
| PR #2 | Phase 1: `feature/open-meteo-historical`, Tasks 1.1–1.6 | merged into `main` | none recorded |
| PR #6 | Task 1.7: `feature/task-1-7-handoff`, commit `c982fa0` | merged into `main` | not reviewed yet |

No team-member review of Member 1's work is recorded in these docs. The project rules (`CLAUDE.md`, section 6) require one.

### 1.4 How the code was produced

- Member 1 used **Claude Code**, an AI coding assistant, to write and test much of the code. The assistant also helped with the documentation.
- Member 1 had each task checked with an independent AI review (ChatGPT) before approving it. This is **not** a review by a team member.
- Earlier notes say each commit carries a `Co-Authored-By: Claude` trailer. This was **not checked** in this update. To verify: `git log --format="%h %s%n%b"`.
- The team decisions are recorded where they were made: ERA5-Land as the primary historical source (Task 1.2, `docs/model_selection.md`), the THI formula and its source (`docs/thi_method.md`), and the GASTAT values and checks (`docs/gastat_hajj_statistics.md`).

## 2. Members 2–4

Open pull requests **#3 (Database), #4 (Processing) and #5 (Dashboard)** are other members' work, matched to the areas above. They are **not reviewed, merged or modified** in this document. Each of them will be reviewed in its own review.

**PR #7** (integration of Member 3's processing branch with `main`) is recorded as **merged into `main`**. No review of PR #7 is recorded in this document.

Add a row to the tables below when there is a real commit, pull request or review, with a link.

### Member 2: Database and SQL

Account `janaaaa7`. Code was written in sessions run by Member 2 with the AI coding assistant Claude Code; each commit carries a `Co-Authored-By: Claude` line. Every SQL and Python file was run and checked before its commit (results below).

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| 2026-12-01 | PostgreSQL schema: 8 tables, 8 foreign keys, view `latest_forecast`, natural keys from `docs/data_contract.md` (`sql/hajj_schema.sql`); idempotent UPSERT loaders for the 72-hour ERA5-Land sample and the 15 GASTAT statistics; quality and analysis queries; safe migration 001 for databases built from the earlier schema; ER diagram image (`docs/hajj_erd.png`) | `0cde8e9`, [PR #3](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/3) | Open / Pending review |
| 2026-12-01 | `src/database/`: connection from `DATABASE_URL` (no password in code), UPSERT of historical weather readings and GASTAT statistics, command line `python -m src.database.load`; offline and integration tests (`tests/test_database_*.py`); `psycopg[binary]` added to `requirements.txt` | `239cf05`, [PR #3](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/3) | Open / Pending review |

Results:
- `0cde8e9`: on a temporary PostgreSQL 19.0 instance, a new build gave 8 tables, 8 foreign keys and 1 view, and `sql/data_quality_checks.sql` returned PASS or 0 for every check; migration 001 on a copy of the earlier schema left all row counts unchanged and produced the same structure as a new build (`pg_dump --schema-only`). On the project database `hajj_heat_stress_v2` (pgAdmin, 2026-12-01): migration 001 committed, 72 weather readings and 15 statistics kept, updated quality checks passed.
- `239cf05`: `pytest` gave 312 passed and 8 skipped without a database, and 320 passed with `TEST_DATABASE_URL` set to a temporary PostgreSQL 19.0 instance. Loading the samples into a test database built the same way as `hajj_heat_stress_v2` (earlier SQL files, then migration 001) reported 72 + 15 rows unchanged (no duplicates).

Notes:
- The database keys proposed in `docs/data_contract.md` (sections 6 and 8) were accepted: `model` is part of `weather_sources`, so `(location_id, source_id, timestamp_utc)` identifies a historical hour and `source_id` identifies the model.
- The forecast loader (`src/processing/load_forecasts.py`) and the THI writer (`src/processing/store_thi.py`) are Member 3's work on `feature/processing-cleaning`, built on this schema and on `src/database`.

### Member 3: Processing, Docker, scheduler, THI

Account `LokiAlshareef`. Code was written in sessions run by Member 3 with the AI assistant Claude; every file was run and tested on Member 3's computer before each commit.

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| 2026-12-02 | Pandas cleaning: types, UTC, missing values flagged, duplicates (`cleaning.py`) | `04a6e13` | pending |
| 2026-12-02 | Validation, Hijri / Gregorian alignment, THI on tables (`validation.py`, `calculate_thi.add_thi_column`) | `efd1df9` | pending |
| 2026-12-02 | Merged Member 2's `member2-database-sql` into the branch to use `src/database` | `7facd6b` | — |
| 2026-12-02 | THI stored in `heat_stress_results` with idempotent UPSERT (`store_thi.py`) | `b0e6637` | pending |
| 2026-12-02 | Hourly scheduler, forecast loader, forecast THI view (`scheduler.py`, `load_forecasts.py`, migration 002) | `7da119c` | pending |
| 2026-12-02 | `Dockerfile`, `docker-compose.yml`; full pipeline run live in Docker | `5db69eb` | pending |
| 2026-12-02 | ETL, data quality, scheduler and Docker documentation (`docs/etl_processing.md`) | commit hash not recorded in this file | pending |
| — | Pull request #4 (Processing): open. Not reviewed or modified in this document. | [PR #4](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/4) | Pending |

Results: 678 tests passed, 8 skipped (database integration tests need `TEST_DATABASE_URL`), on `feature/processing-cleaning` before its integration with `main`. These results do not validate the integrated code. Live Docker run: 216 forecast hours collected and loaded; second run wrote 0 revisions; 72 historical THI values stored. Details: `docs/etl_processing.md`.

### Member 4: Dashboard and integration

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| — | Pull request #5 (Dashboard): open. Not reviewed or modified in this document. | [PR #5](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/5) | Pending |

## 3. Reviews of Member 1's pull requests

| Pull request | Reviewer | Date | Outcome |
|---|---|---|---|
| PR #1, Phase 0 | not recorded | | Merged |
| PR #2, Phase 1 (`feature/open-meteo-historical`) | not recorded | | Merged |
| PR #6, Task 1.7 | not reviewed yet | | Merged |

Details per phase: `docs/progress_log.md`.
