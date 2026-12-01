# Task 1.5: NASA POWER hourly collection and cross-source comparison

> **Status:** collector and comparison TESTED offline: `.venv\Scripts\python.exe -m pytest` gave 250 passed. Live collection of Hajj seasons 1444, 1445, and 1446 ran on 2026-12-01 for all three sites, and the comparison with ERA5-Land ran on the same day. Both products are **modeled grid-cell values**. Neither is a station measurement, and this comparison does **not** show which one is more accurate.

## 1. Source and endpoint

| Item | Value | Source |
|---|---|---|
| Service | NASA POWER (Prediction Of Worldwide Energy Resources), Hourly API v2.10.5 (version taken from the response header) | live response |
| Endpoint | `https://power.larc.nasa.gov/api/temporal/hourly/point` | https://power.larc.nasa.gov/docs/services/api/temporal/hourly/ |
| OpenAPI | https://power.larc.nasa.gov/api/temporal/hourly/openapi.json | |
| Meteorology source | NASA GMAO **MERRA-2** assimilation model. GEOS-IT is used for near-real-time data. | https://power.larc.nasa.gov/docs/methodology/data/sources_meteorology/ |
| Spatial resolution | ½° latitude × ⅝° longitude (about 55 × 65 km here). Hourly data comes "in their original source spatial resolution". | https://power.larc.nasa.gov/docs/methodology/ and the hourly docs |
| Hourly coverage | 2001-01-01 to near real time. GEOS-IT has about 2 days of latency. | hourly docs, sources page |
| Rate limits | No number is published. The API can return HTTP 429. At most 15 parameters per request. | OpenAPI and hourly docs |

**Request used:**
```
https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=T2M%2CRH2M&community=RE&latitude=21.413333&longitude=39.893889&start=20250603&end=20250609&format=JSON&time-standard=UTC
```

## 2. Parameters, units, and time convention

| Code | Long name (in the response) | Unit (in the response) | Our field |
|---|---|---|---|
| `T2M` | Temperature at 2 Meters | `C` | `temperature_c` |
| `RH2M` | Relative Humidity at 2 Meters | `%` | `relative_humidity_pct` |

- `community=RE`: the documented values are AG, HY, SB, and RE. A lowercase `re` was also accepted in our live test.
- `start` and `end` use the format `YYYYMMDD`. Timestamp keys look like `YYYYMMDDHH`.
- **Time standard:** the Hourly API **defaults to LST (Local Solar Time)**, a 15° longitude band "based upon longitude", which "may not match the actual local time zone".
  - The collector always sends `time-standard=UTC` and rejects any response whose `header.time_standard` is not `UTC`.
  - Live check: for these sites, LST values equal the UTC values shifted by +3 h (24 of 24 hours). This matches Riyadh's offset only by coincidence of longitude, so we never rely on it.
- **Fill value:** `header.fill_value = -999.0` (live; also in the OpenAPI example).
  - The collector converts it to `None` and flags it, without interpolating or replacing it.
  - If a parameter is the fill value for every hour, the response is rejected. Live example: dates within the latency window returned 48 of 48 fill values.
- **What the hourly value represents** (an instant or a mean over an hour, and which part of the hour the label marks) is **not documented by POWER**. See section 6.3.
- **Errors:** an unknown parameter gives HTTP 422 with a `messages` list, for example "One of your parameters is incorrect: T2MXX."

## 3. Grid and elevation

- **No grid cell in the response:** `geometry.coordinates` echoes the requested point (rounded) plus an elevation. It does not give the grid cell.
- **Inferred cell:** `merra2_cell()` gives the nearest centre on the regular MERRA-2 grid (latitude −90 + 0.5 j, longitude −180 + 0.625 i). For all three sites it returns **(21.5, 40.0)**.
  - This is an inference, supported by a live test: the three sites returned identical hourly values, while points at (21.20, 39.95) and (21.45, 39.60) returned different values.
- **Same values for all three sites:** in every season, NASA POWER gives **identical series for Mina, Muzdalifah, and Arafat** (`sites_with_identical_series`). NASA POWER cannot separate the three sites.
- **Elevation:** the API reports **592.96 m** for all three sites. Open-Meteo adjusts ERA5-Land to the 90 m DEM elevation of each point (304–351 m). The sources page says MERRA-2 non-wind values are "taken from the model at 2 m above the average elevation of the grid box".

## 4. Collection and quality checks

Code:
- `src/ingestion/nasa_power.py`: collector and CLI.
- `src/ingestion/http_client.py`: shared HTTP handling. Its new `object_pairs_hook` option detects duplicate JSON keys.

For each season and site, the collector:
- requests the same UTC dates as the ERA5-Land collection;
- keeps the 144 hours of the local Hajj window (Asia/Riyadh, 8–13 Dhu al-Hijjah, `src/ingestion/hajj_seasons.py`);
- checks, and fails on:
  - a time standard other than UTC;
  - wrong units or missing parameters;
  - duplicate timestamps (detected in the raw JSON) or malformed ones;
  - T2M and RH2M having different timestamp sets;
  - gaps;
  - a parameter that is all fill values.
- flags single fill values and humidity outside 0–100, but keeps those records.

| Season | Site | API hours | In window | Complete | Fill T / RH | Invalid | Duplicates |
|---|---|---|---|---|---|---|---|
| 1444 | each of the 3 sites | 168 | 144 | yes | 0 / 0 | 0 | 0 |
| 1445 | each of the 3 sites | 168 | 144 | yes | 0 / 0 | 0 | 0 |
| 1446 | each of the 3 sites | 168 | 144 | yes | 0 / 0 | 0 | 0 |

Total: 1,296 records, all valid. Reports: `data/samples/hajj_<season>_nasa_power_quality_report.json`.

## 5. Comparison method

Code: `src/processing/cross_source_comparison.py`. Output: `data/samples/cross_source_comparison_nasa_power_vs_era5_land.json`.

- **Main comparison:** pairs are matched on `(location_key, timestamp_utc)` **exactly as each source publishes them**. No timestamp is changed, and no value is interpolated or adjusted. Both inputs are checked to be UTC and free of duplicates.
- **Statistics:** only pairs where both records are valid are used. Unmatched hours are listed.
- **Differences:** d = NASA POWER − ERA5-Land. The two products are **never averaged** into one series.
- For each variable:
  - **Mean bias** = mean(d).
  - **MAE** = mean(|d|).
  - **RMSE** = √mean(d²).
  - The maximum |d| and the hour when it occurs.
  - The 95th percentile of |d|.
- **Shift sensitivity:** the same statistics for shift k ∈ {−1, 0, +1}.
  - Shift k pairs ERA5-Land at UTC hour t with the POWER value published for hour **t + k**.
  - k = 0 is the main comparison.
  - With k = ±1, one pair is lost at the window edge (n = 143).
  - **A shift with a smaller error is not evidence that it is the correct time convention.** The diurnal cycle, the grid size, and elevation can all move the timing of warming between two products.
- **Reference scale 3.32 °C:**
  - NASA POWER publishes this value for MERRA-2 hourly temperature against 2,599 NCEI ISD surface stations, 2001–2020 (MBE −0.58, MAE 2.40, RMSE 3.32, R² 0.96; the values are means over the comparison years; source: https://power.larc.nasa.gov/docs/methodology/data/sources_meteorology/).
  - It describes typical model–station error **across many stations and years**. It is **not** a quality limit for single records, and it does not involve ERA5-Land.
  - We only count hours with |ΔT| above it, for context. No record is marked invalid because of a difference between the sources.

## 6. Results (2026-12-01)

**Data integrity, re-checked from the local CSVs:**
- 1,296 NASA POWER records: 3 seasons × 3 sites × 144 hours.
- 1,296 unique keys `(location_key, model, timestamp_utc)`, 0 duplicates, 0 missing or invalid values.
- All 9 season–site pairs matched 144 of 144 hours, with 0 unmatched.

**Reminder:** NASA POWER gives **one series for all three sites** (one MERRA-2 cell). The POWER columns below are the same number repeated, not three independent values. Any difference between sites comes from ERA5-Land only.

### 6.1 Temperature (°C), main comparison (published hours, shift 0)

| Season | Site | Mean POWER | Mean ERA5-Land | Bias (P − E) | MAE | RMSE | Max abs diff (UTC) | Hours with abs diff > 3.32 (context only) |
|---|---|---|---|---|---|---|---|---|
| 1444 | Mina | 36.04 | 34.82 | +1.22 | 2.50 | 3.21 | 7.76 (06-29 05:00) | 44 of 144 |
| 1444 | Muzdalifah | 36.04 | 35.07 | +0.97 | 2.47 | 3.11 | 7.56 (06-29 05:00) | 41 |
| 1444 | Arafat | 36.04 | 36.34 | −0.30 | 2.71 | 3.00 | 6.21 (06-26 05:00) | 56 |
| 1445 | Mina | 36.46 | 35.37 | +1.09 | 2.95 | 3.64 | 9.42 (06-18 05:00) | 56 |
| 1445 | Muzdalifah | 36.46 | 35.62 | +0.84 | 2.95 | 3.57 | 9.12 (06-18 05:00) | 58 |
| 1445 | Arafat | 36.46 | 36.70 | −0.24 | 3.04 | 3.50 | 7.92 (06-18 05:00) | 55 |
| 1446 | Mina | 34.77 | 34.11 | +0.67 | 2.69 | 3.24 | 8.10 (06-04 05:00) | 46 |
| 1446 | Muzdalifah | 34.77 | 34.36 | +0.41 | 2.70 | 3.19 | 7.90 (06-04 05:00) | 44 |
| 1446 | Arafat | 34.77 | 35.96 | −1.18 | 3.20 | 3.51 | 5.90 (06-08 20:00) | 73 |

### 6.2 Relative humidity (%), main comparison

| Season | Site | Mean POWER | Mean ERA5-Land | Bias (P − E) | MAE | RMSE | 95th pct abs diff | Max abs diff |
|---|---|---|---|---|---|---|---|---|
| 1444 | Mina | 20.42 | 21.99 | −1.57 | 5.03 | 5.98 | 10.7 | 15.11 |
| 1444 | Muzdalifah | 20.42 | 22.02 | −1.60 | 5.05 | 5.99 | 10.7 | 15.11 |
| 1444 | Arafat | 20.42 | 18.82 | +1.60 | 5.30 | 6.78 | 11.1 | 24.11 |
| 1445 | Mina | 23.92 | 32.57 | −8.65 | 11.87 | 15.73 | 33.22 | 47.83 |
| 1445 | Muzdalifah | 23.92 | 32.64 | −8.72 | 11.91 | 15.77 | 33.22 | 47.83 |
| 1445 | Arafat | 23.92 | 30.17 | −6.25 | 10.75 | 13.59 | 29.37 | 36.97 |
| 1446 | Mina | 16.54 | 22.50 | −5.96 | 6.07 | 8.16 | 15.81 | 24.96 |
| 1446 | Muzdalifah | 16.54 | 22.55 | −6.01 | 6.11 | 8.18 | 15.81 | 24.96 |
| 1446 | Arafat | 16.54 | 18.53 | −1.99 | 2.81 | 3.71 | 7.38 | 10.57 |

### 6.3 Hour representation: what the sources say, and the shift results

| Question | Evidence | Answer |
|---|---|---|
| Does POWER take T2M and RH2M from MERRA-2? | POWER: "Meteorological parameters are derived from NASA's GMAO MERRA-2 assimilation model". The response header says `sources: ["MERRA2", "POWER"]`. RH2M is **computed by POWER** from 2 m temperature, specific humidity, and surface pressure (Meteorology Derived Parameters page). | Yes, MERRA-2. RH2M is derived by POWER, not taken directly. |
| Which MERRA-2 collection (`tavg1_2d_slv` or another)? | No POWER page we read names a collection. The MERRA-2 File Specification (Bosilovich, Lucchesi & Suarez 2016, GMAO Office Note No. 9, v1.1) lists T2M and QV2M in **both** `inst1_2d_asm_Nx` ("1-hourly from 00:00 UTC (instantaneous)") and `tavg1_2d_slv_Nx` ("1-hourly from 00:30 UTC (time-averaged)"). | **Not established.** It could be either. |
| Hourly mean or instant? | The MERRA-2 spec says tavg collections are "averaged over the indicated interval and time stamped with the central time of the interval … 00:30 GMT, 01:30 GMT". The POWER hourly API page says "Provides parameters by hour with average values". The POWER sources page says values are "the average value over the spatial grid" (a spatial statement). | **Not established.** The POWER wording is ambiguous: it may refer to spatial or to temporal averaging. |
| Does the POWER hour label mark the start, middle, or end of the hour? Is MERRA-2 00:30 relabelled to 00:00? | POWER: "If the UTC time is requested the time dimension is returned with no changes." Our live data uses whole hours (HH:00 labels). No page describes how HH:30 averages, if used, become HH labels. | **Not documented.** |
| ERA5-Land side | The ECMWF ERA5-Land documentation lists 2 m temperature and 2 m dewpoint as **instantaneous** parameters, "valid at the specified time". Open-Meteo marks `temperature_2m` and `relative_humidity_2m` as "Instant". | Instant values at the labelled hour. |

**Shift sensitivity results** (k = −1 pairs ERA5-Land at t with POWER at t − 1 h; values are MAE / RMSE / bias):

| Season | Site | Variable | k = −1 | k = 0 (main) | k = +1 |
|---|---|---|---|---|---|
| 1444 | Mina | T °C | 1.92 / 2.49 / +1.24 | 2.50 / 3.21 / +1.22 | 3.31 / 4.27 / +1.24 |
| 1444 | Muzdalifah | T °C | 1.87 / 2.37 / +0.99 | 2.47 / 3.11 / +0.97 | 3.30 / 4.20 / +0.99 |
| 1444 | Arafat | T °C | 2.19 / 2.44 / −0.29 | 2.71 / 3.00 / −0.30 | 3.44 / 3.94 / −0.28 |
| 1445 | Mina | T °C | 2.49 / 3.09 / +1.10 | 2.95 / 3.64 / +1.09 | 3.56 / 4.43 / +1.11 |
| 1445 | Muzdalifah | T °C | 2.46 / 3.02 / +0.85 | 2.95 / 3.57 / +0.84 | 3.58 / 4.38 / +0.85 |
| 1445 | Arafat | T °C | 2.61 / 3.04 / −0.23 | 3.04 / 3.50 / −0.24 | 3.65 / 4.21 / −0.23 |
| 1446 | Mina | T °C | 1.90 / 2.25 / +0.66 | 2.69 / 3.24 / +0.67 | 3.71 / 4.46 / +0.71 |
| 1446 | Muzdalifah | T °C | 1.86 / 2.19 / +0.40 | 2.70 / 3.19 / +0.41 | 3.73 / 4.42 / +0.45 |
| 1446 | Arafat | T °C | 2.46 / 2.85 / −1.20 | 3.20 / 3.51 / −1.18 | 4.09 / 4.45 / −1.14 |
| 1444 | Mina | RH % | 4.85 / 5.86 / −1.64 | 5.03 / 5.98 / −1.57 | 5.59 / 6.63 / −1.59 |
| 1444 | Arafat | RH % | 5.65 / 7.27 / +1.55 | 5.30 / 6.78 / +1.60 | 5.34 / 6.71 / +1.59 |
| 1445 | Mina | RH % | 11.54 / 15.42 / −8.62 | 11.87 / 15.73 / −8.65 | 12.46 / 16.41 / −8.67 |
| 1446 | Mina | RH % | 6.01 / 7.43 / −5.82 | 6.07 / 8.16 / −5.96 | 6.54 / 9.36 / −6.07 |
| 1446 | Arafat | RH % | 3.18 / 4.13 / −1.86 | 2.81 / 3.71 / −1.99 | 3.26 / 4.32 / −2.08 |

(Muzdalifah RH behaves like Mina. The full table is in the JSON output.)

**What these results allow us to say:**
1. For temperature, k = −1 gives a lower MAE and RMSE at every site and in every season. For humidity, the result is mixed (Arafat 1444 and 1446 are best at k = 0). The bias barely changes with k.
2. The shift only changes the hour-to-hour (phase) part of the error. The level differences — the temperature bias of −1.2 to +1.2 °C, and humidity lower in POWER by 6–9 points in 1445 — **are not explained by timing**.
3. A time-representation difference (a time-averaged value in POWER against an instant in ERA5-Land, or a different hour label) is **one possible explanation** for the temperature pattern. So are differences in the diurnal phase caused by the ~55 km cell at 593 m against a ~10 km cell adjusted to 304–351 m. **The available evidence cannot separate these explanations, and no part of the difference is attributed numerically to any factor.**
4. The published timestamps are kept, and the main statistics use shift 0. No data is shifted.

## 7. Limitations

- NASA POWER cannot tell Mina, Muzdalifah, and Arafat apart: one grid cell, identical values. The reports never present them as independent measurements per site.
- The grid cell and its elevation are inferred, not reported, and the POWER elevation is ~250–290 m above the sites.
- **Time representation of POWER hourly values is undocumented** (section 6.3): the MERRA-2 collection used, instant against mean, and the label convention.
- The usage limits are not published as numbers. The collector pauses 0.5 s between requests and makes 3 requests per season.
- The latest ~2 days return fill values, and MERRA-2 is replaced by GEOS-IT near real time. POWER advises ending climate-trend analysis 2 months before near real time.
- Both products are model output. Hourly differences of 3–9 °C mean that heat-stress results depend on the data source, and reports must name the source.
- **To settle the time question:** ask the POWER team (larc-power-project@mail.nasa.gov), or compare against MERRA-2 files from GES DISC (`M2I1NXASM` and `M2T1NXSLV`, which needs an Earthdata login). Neither has been done yet.

## 8. Attribution

POWER's Reference, as required by https://power.larc.nasa.gov/docs/referencing/:
> The data was obtained from National Aeronautics and Space Administration (NASA) Langley Research Center's Prediction Of Worldwide Energy Resources (POWER) project funded through the NASA Earth Science Division.

POWER's Data Reference: "The data was obtained from the POWER Project's Hourly v2.10.5 version on 2026/12/01." It is stored in each raw file's metadata. The POWER Project also asks users to send them a reference to any publication.

## 9. Reproduce

```powershell
.venv\Scripts\python.exe -m src.ingestion.nasa_power --site all --season 1444 --report-dir data/samples
.venv\Scripts\python.exe -m src.ingestion.nasa_power --site all --season 1445 --report-dir data/samples
.venv\Scripts\python.exe -m src.ingestion.nasa_power --site all --season 1446 --report-dir data/samples
.venv\Scripts\python.exe -m src.processing.cross_source_comparison
```

- The comparison also needs the ERA5-Land season CSVs from Task 1.3 in `data/raw/`.
- Raw files go to `data/raw/nasa_power/`, which is not committed.
- Committed sample: `data/samples/nasa_power_mina_20250603_20250609_utc_sample.json` (14 KB, real, unchanged).
