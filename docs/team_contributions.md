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

**Development and verification notes:**

- Dashboard development was carried out by Member 4 with assistance from ChatGPT.
- Dashboard features were manually tested using saved sample data.
- Database query unit tests used mocked connections.
- The full local test suite passed: 286 tests.
- Live PostgreSQL integration and end-to-end data refresh verification are pending.
- Team-member review is pending.

### Reviews of Member 1's PRs

| PR | Reviewer | Date | Outcome |
|---|---|---|---|
| #1 Phase 0 | | | |
| Phase 1 | | | |
