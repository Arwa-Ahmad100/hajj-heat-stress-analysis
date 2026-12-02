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
| Member 2 | Database and SQL | — | — | — | — | — |
| Member 3 | Processing, Docker, scheduler, THI | `04a6e13`, `efd1df9`, `7facd6b` (merge of Member 2's branch), `b0e6637`, `7da119c`, `5db69eb` | `feature/processing-cleaning` | — (to be opened) | — | — (pending) |
| Member 4 | Dashboard and integration | — | — | — | — | — |

Notes:
- `src/processing/calculate_thi.py` and `src/processing/cross_source_comparison.py` sit in Member 3's area. They were written by Member 1 as part of Phase 0 and Task 1.5. Member 3 reviewed `calculate_thi.py` and took it over on 2026-12-02: the formula was kept unchanged, and `add_thi_column` was added (`efd1df9`). `cross_source_comparison.py` is not yet reviewed by Member 3.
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

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| | | | |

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
| 2026-12-02 | ETL, data quality, scheduler and Docker documentation (`docs/etl_processing.md`) | this commit | pending |

Results: 678 tests passed, 8 skipped (database integration tests need `TEST_DATABASE_URL`). Live: 216 forecast hours collected and loaded; second run wrote 0 revisions; 72 historical THI values stored. Details: `docs/etl_processing.md`.

### Member 4: Dashboard and integration

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| | | | |

### Reviews of Member 1's PRs

| PR | Reviewer | Date | Outcome |
|---|---|---|---|
| #1 Phase 0 | | | |
| Phase 1 | | | |
