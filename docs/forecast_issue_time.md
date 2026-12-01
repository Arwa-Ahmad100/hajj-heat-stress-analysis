# Forecast issue time: how we will store it

> **Status:** Probe step 1 was done live on 2026-12-01 (Task 1.4). The Forecast API response has **no** run or initialisation field. Option **A2** (snapshots with change tracking, `model_run_time_utc` = null) is implemented in `src/ingestion/open_meteo_forecast.py`. See `docs/forecast_collection.md`. Option A1 (Single Runs API) remains an optional extension, and probe step 2 was not run. The rest of this file is the original research, kept for reference.

## 1. The distinction we must keep

| Term | Meaning | Field in our data |
|---|---|---|
| **Collection time** | When our collector fetched the data | `retrieved_at_utc` |
| **Model run (issue) time** | The initialisation time of the weather model run that produced the forecast | `model_run_time_utc` (nullable) |
| **Valid time** | The hour the value describes | `timestamp_utc` |
| **Lead time** | Valid time minus model run time | derived, only when run time is known |

We must never store `retrieved_at_utc` as the forecast issue time.

## 2. What the Open-Meteo APIs offer

**Single Runs API.** Its `run=` parameter selects a model run by initialisation time. The documentation states that this is "the UTC reference time at which the observations are taken — not the time at which the forecast output becomes publicly available." ([Open-Meteo Single Runs API](https://open-meteo.com/en/docs/single-runs-api))

Availability limits: ECMWF IFS HRES at 9 km is archived from March 2024; all other models from 2nd of April 2026 ([Open-Meteo Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api)). This matters for Hajj seasons in 2024 and 2025. For those years, only ECMWF may be available through this API. This must be checked with a real request.

**Previous Runs API.** It is not a run-based API. It archives the same high-resolution models as the Historical Forecast API, but provides each variable at a fixed lead-time offset: 1, 2, 3, up to 7 days ahead ([Open-Meteo Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api)). So it gives forecasts by lead time, not by issue time. It does not answer "which run produced this value?" and is not suitable for our `forecast_issue_time` field.

**Availability time is a different field.** The model-updates page describes last_run_availability_time: The time when the data is actually accessible on the API server. This is when the data became accessible, which is not the same as the run's initialisation time ([Open-Meteo Model Updates](https://open-meteo.com/en/docs/model-updates)).

**Forecast API.** The standard forecast API stitches the forecast data to the previous run without gaps or discontinuities, so the hourly timeseries always reflects the latest available initialisation ([Open-Meteo docs](https://open-meteo.com/en/docs)). The run time of each individual hour is therefore not exposed by the normal forecast endpoint, as far as the documentation I could read shows. This is an item to confirm in the probe.

## 3. Options

| Option | How it works | Pros | Cons |
|---|---|---|---|
| **A1. Single Runs per cycle** | For each model run, request `run=` through the Single Runs API and store `model_run_time_utc`. | Exact issue time. Full run output. Supports revision analysis. | More requests. Per-model availability limits. Needs a probe to confirm run cycles and limits. |
| **A2. Forecast API snapshots** | Each hourly collection stores the current values with `retrieved_at_utc`. A value is inserted only if it differs from the last stored value. | Simple. Uses one endpoint. Shows real revisions over time. | `model_run_time_utc` stays NULL unless the probe shows it. Revisions are visible by collection time, not by run. |
| **B. Latest value only** | Keep one row per valid hour, overwritten on change. | Smallest and simplest. | Loses revision history. Does not meet the "meaningful updates" goal well. |

**Recommendation (pending probe):** Option **A2** as the baseline, because it is simple, uses the main recurring source, and records real revisions by collection time. Add **A1** for selected historical or comparison runs if the probe confirms that `run=` works for the models we need.

Note that A2 is not the same as option A from the earlier plan. It does not provide issue time unless A1 is added.

## 4. Proposed table design (not yet implemented)

`forecast_readings` (separate from historical readings):

- `forecast_id` (PK)
- `location_id` (FK), `source_id` (FK)
- `timestamp_utc` (valid time)
- `collected_at_utc` (collection time, from `retrieved_at_utc`)
- `model_run_time_utc` (nullable, filled only when the source provides it)
- values: `temperature_c`, `relative_humidity_pct`, and others as needed
- `UNIQUE (location_id, source_id, timestamp_utc, collected_at_utc)` so that each snapshot is stored once

Duplicate prevention: a collection cycle stores a row only when values have changed, using a stored hash of the values. This satisfies "avoid inserting duplicate records" without losing revisions.

## 5. Probe to run before deciding (Member 1, on a machine with internet access)

1. Call the Forecast API for one test coordinate and save the response. Check whether any field identifies the run.
2. Call the Single Runs API with a `run=` value for one past date and one model. Save the response. Check the response metadata.
3. Record the availability limits observed, the rate-limit headers if any, and the error responses for an invalid `run=`.
4. Update this document and `docs/data_sources.md` with the results and the date.

Until the probe is done, the status of this document is **NOT TESTED**.
