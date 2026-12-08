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
| Member 3 | Processing, Docker, scheduler, THI | — | — | — | — | — |
| Member 4 | Dashboard and integration | `c181d51`, `9664868`, `d36d4b6`, `b1419f3`, `47b2d40`, `7d7777b`, `f2e9059` | `feature/dashboard` | Not opened yet | — | — (pending) |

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

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| | | | |

### Member 3: Processing, Docker, scheduler, THI

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| | | | |

### Member 4: Dashboard and integration

| Date | Task | Commit / PR | Review |
|---|---|---|---|
| 2026-12-04 | Initial Streamlit dashboard and read-only database queries | `c181d51` | Pending |
| 2026-12-04 | Unit tests for dashboard database queries (2 passed) | `9664868` | Pending |
| 2026-12-04 | PostgreSQL integration code and manual refresh option | `d36d4b6` | Pending |
| 2026-12-04 | Historical and forecast weather visualization | `b1419f3` | Pending |
| 2026-12-04 | Automatic dashboard refresh with configurable intervals | `47b2d40` | Pending |
| 2026-12-04 | Multi-site weather comparison dashboard | `7d7777b` | Pending |
| 2026-12-04 | Streamlit dependency and full test suite verification (286 passed) | `f2e9059` | Pending |
| 2026-12-07 | Forecast THI integration, PostgreSQL verification, and full test suite (286 passed) | `9e7b918` | Pending |

**Additional integration verification (2026-12-08):**

- Verified successful PostgreSQL connectivity and dashboard data retrieval.
- Tested the integration using 216 newly collected forecast records.
- Confirmed that the dashboard displayed the updated forecast date range.
- Verified automatic periodic dashboard refresh.
- Documented the integration test results and remaining verification requirements.


**Development and verification notes:**

- Dashboard development was carried out by Member 4 with assistance from ChatGPT.
- Dashboard features were manually tested using both saved sample data and PostgreSQL.
- Successfully established a local PostgreSQL 17 environment on Windows for dashboard integration testing.
- Verified integration with the database components developed by Member 2 and the processing components developed by Member 3.
- Integrated forecast THI visualization using Member 3's `latest_forecast_thi` database view.
- Verified historical weather and THI visualization using 72 historical sample records.
- Verified forecast visualization using 432 stored forecast revision records from two collection runs.
- Verified that 216 additional forecast revisions were inserted without reinserting the 216 existing records.
- Successfully displayed updated forecasts, THI values, and forecast revision numbers in the dashboard.
- Verified single-site analysis, multi-site comparison, date filtering, and dashboard refresh functionality.
- Updated dashboard query unit tests to include forecast THI retrieval.
- Dashboard query unit tests: 2 passed in 4.48 seconds.
- Full local test suite: 286 passed in 3.09 seconds on 2026-12-05.
- Local database integration was verified using native PostgreSQL rather than Docker.
- Final branch integration, independent automatic data refresh verification, and team-member review are pending.


### Reviews of Member 1's PRs

| PR | Reviewer | Date | Outcome |
|---|---|---|---|
| #1 Phase 0 | | | |
| Phase 1 | | | |
