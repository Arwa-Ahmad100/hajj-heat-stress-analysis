# Dashboard redesign: change log, run instructions and verification

Branch: feature/dashboard-redesign (the branch was created by the team; these changes are not committed).

Status legend (CLAUDE.md section 4):
- TESTED: an offline test ran and passed (command and result below).
- WRITTEN, NOT TESTED LIVE: code exists; it has not been run against the team's PostgreSQL database, Docker or a browser.
- NOT STARTED: not implemented.

## 1. What the dashboard shows

| Page | Content | Status |
|---|---|---|
| Executive Overview | Hajj season selector (full stored period or one of the documented seasons), period filter, peak THI per site, hourly THI lines, hourly heatmap when the period spans two or more days, seasonal comparison, short generated insights, collection time separate from observation hour | TESTED (offline) for the season comparison; WRITTEN, NOT TESTED LIVE for the page |
| Site Intelligence | Site map, peak hours, hour-of-day profile, heatmap, temperature and humidity context, grid-cell caveats, optional user-set threshold labelled as exploratory | TESTED (offline with synthetic data); WRITTEN, NOT TESTED LIVE |
| Forecast Intelligence | Stored ECMWF IFS coverage per site, latest valid revision per hour, breaks at missing hours, peak forecast THI, highest forecast hours, notes on stored hours in the past | TESTED (offline) for the line-break rule; WRITTEN, NOT TESTED LIVE |
| Data Pipeline and Quality | Pipeline stages with database counts, source counts, invalid and missing values, duplicate check, forecast revision summary, last scheduler run from data/state/scheduler_runs.jsonl | TESTED (offline with synthetic data); WRITTEN, NOT TESTED LIVE |
| Data Explorer | Dataset selector, site, date, THI and temperature filters, table, CSV download, source fields | TESTED (offline with synthetic data); WRITTEN, NOT TESTED LIVE |

Time labels: stored values are UTC. Each page labels times as Saudi Arabia time (UTC+3), and the collection time is labelled separately from the observation hour.

Seasons: the season windows come from src/ingestion/hajj_seasons.py. Each season covers 8 to 13 Dhu al-Hijjah in local days. The announcement source for each season is listed in that file. Seasons with no stored readings show no value; no value is estimated.

## 2. Visual design

- Light theme set in .streamlit/config.toml (base light, project palette). Widget text, input boxes, tables and chart axes use dark text on white.
- Typography (dashboard/theme.py): page title 32 px, section titles 22 px, body 16 px, labels 14 px.
- Colours: white #FFFFFF, green #177245, orange #ED8B2C, yellow #F4C542, dark text #202B26, secondary text #52635A (muted text in the code is #5B6660), light section background #F6F8F5.
- NOT TESTED LIVE: a browser check of the contrast and layout. Run it locally (section 5).

## 3. Forecast gap rule

- A missing forecast hour is no longer joined by a straight line. dashboard/charts.py inserts an empty point at each gap, and Plotly stops the line there.
- The same rule applies to historical lines. A gap is shown as a break, not as a trend.
- Tests: tests/test_dashboard_charts.py (3 tests, passed).

## 4. Database check (read-only)

scripts/dashboard_database_check.py runs only SELECT statements in a read-only session. It reports:
- table counts (including hajj_statistics and ingestion_runs);
- readings per source and model, with invalid rows;
- season coverage per site against the expected hours of each season window (ERA5-Land and NASA POWER);
- referential integrity (readings without location or source, THI rows without a reading, THI rows from invalid readings, forecast revisions without location);
- duplicate (location, source, timestamp) rows;
- valid readings without THI;
- recalculation of every stored THI value with src/processing/calculate_thi.py, compared with the stored value to 3 decimals;
- the last scheduler run from data/state/scheduler_runs.jsonl.

Exit codes: 0 = all checks pass, 1 = a check failed, 2 = the database cannot be read (the connection string is never printed).

Tests: tests/test_dashboard_check_script.py (3 tests, passed, offline with a fake cursor). The script itself has NOT been run against the live database.

## 5. Run instructions (PowerShell, from the project root)

Replace the placeholder with your own local value. Do not paste it into reports.

    .venv\Scripts\python.exe -m pip install -r requirements.txt
    $env:DATABASE_URL = "postgresql://USER:PASSWORD@localhost:5433/YOUR_DATABASE"

Record the database state before loading:

    .venv\Scripts\python.exe -m scripts.dashboard_database_check --json-out data\state\db_check_before.json

Load the three historical season CSVs and the GASTAT statistics (idempotent: running the same command again inserts nothing):

    .venv\Scripts\python.exe -m src.database.load --weather-csv data\raw\hajj_1444_era5_land_hourly.csv --weather-csv data\raw\hajj_1445_era5_land_hourly.csv --weather-csv data\raw\hajj_1446_era5_land_hourly.csv --gastat-csv data\samples\gastat_hajj_statistics.csv

Calculate THI for stored readings and collect the latest forecasts (one scheduler run):

    .venv\Scripts\python.exe -m src.processing.scheduler --once

Record the database state after loading and check the result:

    .venv\Scripts\python.exe -m scripts.dashboard_database_check --json-out data\state\db_check_after.json

Run the offline tests:

    .venv\Scripts\python.exe -m pytest tests\test_dashboard.py tests\test_dashboard_analysis.py tests\test_dashboard_queries.py tests\test_dashboard_app.py tests\test_dashboard_charts.py tests\test_dashboard_season.py tests\test_dashboard_check_script.py -q

Start the dashboard:

    .venv\Scripts\python.exe -m streamlit run dashboard\app.py

Run the whole offline suite (the smoke-test module needs the scripts package, which is present in the repository):

    .venv\Scripts\python.exe -m pytest -q

## 6. Results in the development sandbox (no database, no Docker, no browser)

- Dashboard test set (7 files): 52 passed.
- Whole offline suite (tests folder, excluding tests/test_ingestion_smoke_test.py, which needs a package that was not in the sandbox copy): 658 passed, 8 skipped. The 8 skipped tests are the PostgreSQL integration tests, which need TEST_DATABASE_URL.
- Streamlit was started headless in an earlier round and its health endpoint returned HTTP 200.

These results are not live results. The live checks are yours (section 5).

## 7. Changes in this round

Modified:
- dashboard/charts.py: gap rule (break_gaps) applied to every line chart.
- dashboard/theme.py: font sizes per the typography rule.
- dashboard/views/executive.py: season selector, season comparison table, hourly heatmap for multi-day periods, observation hour and collection time labelled separately.
- dashboard/views/forecast.py: notes on missing hours and on stored hours in the past.
- docs/dashboard_redesign.md: this file.

Created:
- .streamlit/config.toml: native light theme.
- scripts/dashboard_database_check.py: read-only database check.
- tests/test_dashboard_charts.py, tests/test_dashboard_season.py, tests/test_dashboard_check_script.py.

## 8. Not done (open items)

- Run status is not written to ingestion_runs. The scheduler records each run in data/state/scheduler_runs.jsonl, and the dashboard reads that log. Writing ingestion_runs rows would change the scheduler (a team module), and it needs a live run to test, so it was not changed here. Until it is, the pipeline page shows that table as not available.
- NASA POWER is not loaded into PostgreSQL by any command in src/database/load.py. The multi-source comparison (Open-Meteo vs NASA POWER) is therefore not on any dashboard page. The report already produced by the team (data/samples/cross_source_comparison_nasa_power_vs_era5_land.json) can be shown in a later round.
- GASTAT: the load command is given above, but whether the 15 official values are already in hajj_statistics is unknown until the database check runs.
- Upsert idempotency: the load commands are written to be idempotent, but the repeat run has not been executed by me. Run the load command twice and compare the two database checks.
- Browser check of contrast, layout and transition speed: not done.
- Docker and scheduler live behaviour: not run here.
- Forecast revision history: the page shows a summary per site, not a timeline of each revision.
- Performance: the dashboard caches database reads for five minutes, and there is no measured before and after timing yet.
