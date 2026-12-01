# Task 1.4: Open-Meteo forecast collector and change tracking

> **Status:** TESTED offline: `.venv\Scripts\python.exe -m pytest` gave 214 passed. Live collections ran on 2026-12-01 for all three sites. **No real change in forecast values has been observed yet.** Every live collection so far came from the same model run (00:00 UTC). Change detection is therefore verified with **synthetic data only**, plus a real check that unchanged values write no revision and new hours are recorded as first observations.

Code:
- `src/ingestion/open_meteo_forecast.py`: collector and CLI.
- `src/ingestion/forecast_revisions.py`: change tracking.
- `src/ingestion/http_client.py`: HTTP handling.

## 1. Forecast window: `forecast_hours=72`

Wording in the Forecast API documentation (https://open-meteo.com/en/docs, read 2026-12-01):
- `forecast_days` (0–16, default 7): the hourly series "always starts at 0:00 today", so it returns whole calendar days from 00:00 UTC.
- `forecast_hours` / `past_hours`: "Instead of using the current day as a reference, the current hour ... is used."

Live check (Mina, `ecmwf_ifs`, 2026-12-01):

| Request (at about 07:21 UTC) | Hours | First valid time | Last valid time |
|---|---|---|---|
| `forecast_days=3` | 72 | 2026-12-01 00:00 | 2026-12-03 23:00 (7 of these hours were already past) |
| `forecast_hours=72` | 72 | **2026-12-01 07:00** | 2026-12-04 06:00 |
| `forecast_hours=72&past_hours=2` | 74 | 2026-12-01 05:00 | 2026-12-04 06:00 |
| `forecast_hours=384` | 384 | 07:00 | +383 h (the last 30 hours null) |
| `forecast_hours=385` | HTTP 400 "Allowed range 0 to 384" | | |
| `forecast_hours=0` | HTTP 200 with 0 hours, which our parser rejects as "no hours" | | |

**Decision:** for periodic updates, the collector uses `forecast_hours=72` and no `past_hours`. Each run then covers the next 72 hourly steps from the current hour, whatever the time of day. With `forecast_days=3`, a run at 23:00 would hold 23 past hours and only 49 ahead. 72 h also stays inside the 90 h range where IFS HRES output is natively hourly.

**Checks:**
- The collector fails a site if it does not receive exactly `forecast_hours` hours.
- It records `window_starts_at_retrieval_hour` for each site.

## 2. Five kinds of time

| Concept | Field | Meaning |
|---|---|---|
| Forecast valid time | `valid_time_utc` | The hour the value describes. The value is an *instant* value at that hour. |
| Collection (retrieval) time | `retrieved_at_utc` | When our collector received the response, from our clock in UTC |
| Model initialisation time | `model_run_time_utc` | When the model run started. **Always null** (section 3). Never filled with the collection time. |
| Current hour | `time_relation = "current"` | The hour slot that contains the retrieval time: `valid ≤ retrieved < valid + 1 h`. With `forecast_hours`, this is the first hour, and its instant is already some minutes old. |
| Future hours | `time_relation = "future"` | `valid > retrieved`. 71 per site in a normal 72-hour run. |
| Past hours | `time_relation = "past"` | The whole hour slot ended before retrieval. 0 with `forecast_hours`. They would appear with `forecast_days` or `past_hours`, and they are never called future forecasts. |

- `hours_after_retrieval = valid − retrieved`: −0.43 to +70.57 in the live run. It is **not** a lead time, because a lead time needs the run time.
- Storage is always UTC. For display, convert to `Asia/Riyadh` (UTC+3). Example: 12:00 UTC is 15:00 in Riyadh.

## 3. Why `model_run_time_utc` is null

- The response has no run field. We checked the documentation and the live response keys.
- The documentation says forecasts are "stitched to the previous run", so one response can mix runs.
- The model metadata endpoint (`https://api.open-meteo.com/data/ecmwf_ifs/static/meta.json`) reports the latest run on the server. The model-updates page says these times "do not directly correlate" with the Forecast API. We store it as context only, under `model_metadata.before_request` and `model_metadata.after_request`.
- Live example: run 2026-12-01 00:00 UTC, available 07:01:48 UTC, updated every 6 h.
- **Optional extension (not built):** the Single Runs API (`https://single-runs-api.open-meteo.com/v1/forecast?...&run=YYYY-MM-DDTHH:MM`) returns one known run. It would allow true lead times.

## 4. Forecast change tracking

**Logical key:** `(location_key, model, valid_time_utc)`.

**First observation versus changed revision:**

| `change_type` | When | `revision` | `previous_value_fingerprint` | `changed_fields` |
|---|---|---|---|---|
| `first_observation` | The first collection that returns this key | 1 | null | `[]` |
| `value_changed` | A later collection returns different values for the key | previous + 1 | the previous fingerprint | `["temperature_c"]`, `["relative_humidity_pct"]`, or both |
| (nothing written) | The values equal the latest revision | — | — | — |

**Rules:**
- Values are compared exactly as the API returns them (0.1 °C, 1 %), with no tolerance.
- `value_fingerprint` is the SHA-256 of the two values only. It contains no retrieval time, run id, or file name.
- `first_seen_at_utc` and `first_seen_run_id` record the collection that first returned these values. A later identical collection does not overwrite them.
- History is never edited, only appended. `RevisionStore.history(site, model, valid_time)` returns every revision.
- A revision is not a model run. It means "our collector first saw these values at this time".
- Hours with a missing value are not turned into revisions, and they are counted as `skipped_missing_values`.

**Reliability of the JSON Lines files (`data/state/`):**
- All lines of a run are written with one write call, then `flush` and `fsync`.
- Revisions are written before the run line. If the process stops between the two, the next run compares values, finds them unchanged, and writes no duplicates (tested).
- The same `run_id` applied twice writes nothing the second time (`already_applied: true`).
- If a write is cut off, the last line has no newline. Reading ignores that fragment. The next write moves it to `forecast_revisions.jsonl.partial-<n>` and truncates it, so the store stays valid (tested).
- A broken line in the **middle** of a file is never skipped silently: reading raises `CorruptStoreError`.

### Results

| Check | Data | Result |
|---|---|---|
| Live run 1, 07:15:13 UTC (`forecast_days=3`, first version) | real | 216 first observations |
| Live run 2, 07:15:21 UTC (`forecast_days=3`) | real | 216 unchanged, **0 revisions**, `identical_to_previous_run: true`, same snapshot fingerprint |
| Live run 3, 07:25:37 UTC (`forecast_hours=72`, final version) | real | **195 unchanged** (overlapping hours 07:00 1 Dec – 23:00 3 Dec × 3 sites), **21 first observations** (00:00–06:00 4 Dec × 3 sites), **0 changed**. `identical_to_previous_run` is false because the window moved, not because values changed. |
| Temperature-only change, humidity-only change, both | synthetic | detected, `changed_fields` correct |
| Changing back to an earlier value | synthetic | new revision (3) |
| Full history kept across 4 collections | synthetic | revisions 1, 2, 3 with the right `change_type` |
| Same run applied twice, crash between files, cut-off last line, broken middle line | synthetic | no duplicates, fragment moved aside, error raised |
| Models and sites kept apart; duplicate key in one run rejected | synthetic | passed |

Note: the local store contains lines from runs 1 and 2, written before `change_type` existed. Those lines lack `change_type` and `changed_fields`; their revision numbers are still valid. The store is local only, and deleting `data/state/` starts a clean store.

## 5. Retention policy (proposal until PostgreSQL exists)

| Data | Where | Kept |
|---|---|---|
| Raw responses | `data/raw/open_meteo_forecast/` | All, locally. After PostgreSQL loading is in place: keep 30 days, then delete files whose revisions are loaded (team decision) |
| Revisions | `data/state/forecast_revisions.jsonl` | All revisions, append-only, one line per first observation or change |
| Run log | `data/state/forecast_runs.jsonl` | One line per run, including identical reruns |
| Interrupted fragments | `data/state/*.partial-<n>` | Kept for inspection, never read back |
| Samples | `data/samples/open_meteo_forecast_*` | One small labelled live sample per site (run 3) and the reports of runs 1–3 |

## 6. Data quality (live run 3, final version)

- 216 records (3 × 72), all valid.
- 0 missing, 0 invalid, 0 duplicate keys.
- Valid times 2026-12-01 07:00 to 2026-12-04 06:00 UTC.
- `time_relation_counts`: past 0, current 3, future 213 (1 and 71 per site).
- `model_run_time_utc_known: false`.

| Site | Grid cell (IFS) | Distance | T range °C | RH range % | 1 Dec 12:00 UTC (15:00 Riyadh) |
|---|---|---|---|---|---|
| Mina | 21.405973, 39.857143 | 3.89 km | 19.6 – 31.2 | 36 – 95 | 31.2 °C, 39 % |
| Muzdalifah | 21.335676, 39.908257 | 5.03 km | 19.6 – 32.5 | 34 – 94 | 32.5 °C, 37 % |
| Arafat | 21.335676, 40.000000 | 2.96 km | 20.3 – 33.0 | 35 – 91 | 33.0 °C, 35 % |

With IFS, the three sites are in three different grid cells. With ERA5-Land, Mina and Muzdalifah share a cell. Forecast and historical values are different products: do not mix them without `data_type` and `model`.

## 7. From JSON Lines to PostgreSQL without losing identity

- **Revisions table:** each line in `forecast_revisions.jsonl` becomes one row.
  - Natural key: `(location_id, source_id, model, valid_time_utc, revision)`.
  - `location_key` maps to `locations.location_id`, and `source` to `weather_sources.source_id`. `model` stays a column, or becomes part of the source row.
- **Idempotent loading:** loading the same JSONL twice is a no-op with `INSERT ... ON CONFLICT (natural key) DO NOTHING`, because a revision line never changes after it is written.
- **Same check inside the database:** "same values?" compares against the latest revision per `(location_id, source_id, model, valid_time_utc)`, using the same `value_fingerprint`.
- **Run log:** `forecast_runs.jsonl` maps to `ingestion_runs`, keyed by `run_id`.
- **Unchanged fields:** `first_seen_at_utc`, `first_seen_run_id`, and `raw_file` keep the provenance. `model_run_time_utc` stays nullable and null.
- **Never mixed:** historical rows (`data_type='historical'`, keyed by `timestamp_utc`) and forecast rows (`data_type='forecast'`, keyed by `valid_time_utc` and `revision`).

## 8. Later integration (not built now)

| Component | Plan |
|---|---|
| **Scheduler** | Run the CLI every hour. Each run makes 3 forecast requests and up to 6 metadata requests (metadata is not counted toward the limits, according to the docs), far below the free limits of 600/min, 5,000/hour, and 10,000/day. Identical values write no revisions. Option: skip a run when `last_run_initialisation_time` has not changed. |
| **Docker** | A collector container runs the CLI. `data/raw` and `data/state` are mounted volumes. The model and `forecast_hours` come from environment variables. |
| **PostgreSQL** | Section 7. |
| **Streamlit** | Shows the latest revision per key in Asia/Riyadh time, `retrieved_at` as "last updated", and optionally the revision history for one hour. |

## 9. How to run

```powershell
.venv\Scripts\python.exe -m src.ingestion.open_meteo_forecast --site all
.venv\Scripts\python.exe -m src.ingestion.open_meteo_forecast --site mina --model ecmwf_ifs025 --forecast-hours 48
.venv\Scripts\python.exe -m src.ingestion.open_meteo_forecast --site all --no-tracking
```

Exit code 0 means every site succeeded. Logs go to stderr with UTC times. The summary goes to stdout.
