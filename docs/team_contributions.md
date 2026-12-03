# Team contributions

> **Status:** In progress. Record only real commits, Issues, PRs, and reviews that can be checked in Git or on GitHub. Do not create contribution history, and do not assign work to a member without evidence.

## How the current code was produced

- All commits so far were authored by the GitHub account `Arwa-Ahmad100` (Member 1).
- The code was written in development sessions run by Member 1 with the AI coding assistant Claude Code. Each commit carries a `Co-Authored-By: Claude` line, and GitHub shows "2 contributors" on these commits for that reason.
- Every task was reviewed by Member 1 with an independent AI review (ChatGPT) before approval.
- **No team-member review has been recorded yet.** Review by another member is required before merging (CLAUDE.md §6).

## Contributions recorded so far

| Member | Area | Commits | Branches | Pull Requests | Reviews given | Reviews received |
|---|---|---|---|---|---|---|
| Member 1 (Arwa Ahmed) | Data collection and APIs | `9567084`, `601e1d0`, `0fa15e4`, `6a8ee25`, `d8dfe70`, `706e9d6`, `bb764ec` | `setup/project-structure`, `feature/open-meteo-historical` | PR #1 (Phase 0, open). Phase 1 PR: see below | — | — (pending) |
| Member 2 | Database and SQL | `0cde8e9`, `239cf05` | `member2-database-sql` | [PR #3](https://github.com/Arwa-Ahmad100/hajj-heat-stress-analysis/pull/3) (Open / Pending review) | — | — (pending) |
| Member 3 | Processing, Docker, scheduler, THI | — | — | — | — | — |
| Member 4 | Dashboard and integration | — | — | — | — | — |

Notes:
- `src/processing/calculate_thi.py` and `src/processing/cross_source_comparison.py` sit in Member 3's area. They were written by Member 1 as part of Phase 0 and Task 1.5. Member 3 should review them and take over ownership.
- `docs/data_contract.md` proposes keys for the database. They are proposals for Member 2 to accept or change; no SQL has been written.

## Task log (Member 1)

| Date | Task | Commit | Result |
|---|---|---|---|
| 2026-12-01 | Phase 0: repository structure and documentation | `9567084`, `601e1d0` | Pushed; PR #1 open, targeting `main` |
| 2026-12-01 | Task 1.1: Open-Meteo historical collector, verified coordinates | `0fa15e4` | 102 tests passed |
| 2026-12-01 | Task 1.2: model comparison, Hajj date verification | `6a8ee25` | Documented in `docs/model_selection.md` |
| 2026-12-01 | Task 1.3: ERA5-Land collection, Hajj seasons 1444–1446 | `d8dfe70` | 1,296 records; 133 tests passed |
| 2026-12-01 | Task 1.4: forecast collector and revision tracking | `706e9d6` | 214 tests passed |
| 2026-12-01 | Task 1.5: NASA POWER and cross-source comparison | `bb764ec` | 1,296 records; 250 tests passed |
| 2026-12-01 | Documentation for GitHub publication | see `git log` | README, progress log, sample index |

Details per phase: `docs/progress_log.md`.

## To be filled by the other members

Add a row when there is a real commit, PR, or review. Link it.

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

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| | | | |

### Member 4: Dashboard and integration

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| | | | |

### Reviews of Member 1's PRs

| PR | Reviewer | Date | Outcome |
|---|---|---|---|
| #1 Phase 0 | | | |
| Phase 1 | | | |
