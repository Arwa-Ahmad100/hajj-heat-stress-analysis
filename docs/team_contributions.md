# Team contributions

> **Status:** Updated 2026-12-09. This file records only what can be checked in Git or on GitHub. Member 1's work is listed separately from the pull requests of Members 2–4, which are not reviewed here. Items marked "to verify" need a check with `git log` before the report is written (commit authors and the `Co-Authored-By` trailers).

## 1. Member 1 (Arwa Ahmed): Data collection and APIs

Member 1 is responsible for **Data Collection & APIs**: the collectors for Open-Meteo historical (ERA5-Land), Open-Meteo forecast (ECMWF IFS), NASA POWER (MERRA-2), GASTAT seasonal statistics, the Hajj season dates, the shared Phase 0 setup, and the handoff package for Members 2–4.

### 1.1 Commits (Phase 0 and Tasks 1.1–1.7)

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
| Task 1.7: handoff package | `c982fa0` | `feature/task-1-7-handoff` (pushed; PR #6 open, not merged) | Handoff document, data contract v0.6, smoke test, handoff samples |

Authors of these commits: **to verify** with `git log --format="%h %an <%ae> %s"`. This has not been checked in these docs.

### 1.2 Pull requests and reviews

| Pull request | Content | State (reported by Member 1, 2026-12-09) | Reviews |
|---|---|---|---|
| PR #1 | Phase 0 | merged into `main` | none recorded |
| PR #2 | Phase 1: `feature/open-meteo-historical`, Tasks 1.1–1.6 | merged into `main` | none recorded |
| Task 1.7 | PR #6 (open, targets `main`, not merged) | `feature/task-1-7-handoff`, commit `c982fa0` | — |

No team-member review of Member 1's work is recorded in these docs. The project rules (`CLAUDE.md`, section 6) require one.

### 1.3 How the code was produced

- Member 1 used **Claude Code**, an AI coding assistant, to write and test much of the code. The assistant also helped with the documentation.
- Member 1 had each task checked with an independent AI review (ChatGPT) before approving it. This is **not** a review by a team member.
- Earlier notes say each commit carries a `Co-Authored-By: Claude` trailer. This was **not checked** in this update. To verify: `git log --format="%h %s%n%b"`.
- The team decisions are recorded where they were made: ERA5-Land as the primary historical source (Task 1.2, `docs/model_selection.md`), the THI formula and its source (`docs/thi_method.md`), and the GASTAT values and checks (`docs/gastat_hajj_statistics.md`).

### 1.4 Shared files outside Member 1's area

- `src/processing/calculate_thi.py` and `src/processing/cross_source_comparison.py` were written by Member 1 (Phase 0 and Task 1.5). They belong to **Member 3's area**. Member 3 should review them and take over ownership.
- `docs/data_contract.md` proposes keys and types for the database. They are proposals for Member 2 to accept or change. No SQL has been written.

## 2. Members 2–4

| Member | Area | Commits | Pull requests | Reviews |
|---|---|---|---|---|
| Member 2 | Database and SQL | none recorded | PR #3 (open) | none recorded |
| Member 3 | Processing, Docker, scheduler, THI | none recorded | PR #4 (open) | none recorded |
| Member 4 | Dashboard and integration | none recorded | PR #5 (open) | none recorded |

Open pull requests **#3 (Database), #4 (Processing) and #5 (Dashboard)** are other members' work, matched to the areas above. They are **not reviewed, merged or modified** in this document. Each of them will be reviewed in its own review.

Add a row to the tables below when there is a real commit, pull request or review, with a link.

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
| | | | |

## 3. Reviews of Member 1's pull requests

| Pull request | Reviewer | Date | Outcome |
|---|---|---|---|
| PR #1, Phase 0 | not recorded | | |
| PR #2, Phase 1 (`feature/open-meteo-historical`) | not recorded | | |
| PR #6, Task 1.7 | not reviewed yet (open, not merged) | | |

Details per phase: `docs/progress_log.md`.
