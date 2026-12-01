# Task 1.3: Historical Hajj-season weather collection (ERA5-Land)

> **Status:** Collected live on 2026-12-01 for seasons 1444, 1445, and 1446 AH, with `models=era5_land`, for the three sites. TESTED: `.venv\Scripts\python.exe -m pytest` gave 133 passed. The values are **modeled grid-cell values**, not station measurements. Descriptive statistics only. No THI and no risk categories.

## 1. Season windows

Source and derivation: `docs/model_selection.md`, section 1. Code: `src/ingestion/hajj_seasons.py`.

| Season | Local days (Asia/Riyadh, 8–13 Dhu al-Hijjah) | UTC window [start, end) | API request (UTC dates) | Hours |
|---|---|---|---|---|
| 1444 AH | 2023-06-26 to 2023-07-01 | 2023-06-25 21:00 → 2023-07-01 21:00 | 2023-06-25 to 2023-07-01 (168 h) | 144 |
| 1445 AH | 2024-06-14 to 2024-06-19 | 2024-06-13 21:00 → 2024-06-19 21:00 | 2024-06-13 to 2024-06-19 (168 h) | 144 |
| 1446 AH | 2025-06-04 to 2025-06-09 | 2025-06-03 21:00 → 2025-06-09 21:00 | 2025-06-03 to 2025-06-09 (168 h) | 144 |

How the window is built:
1. Local midnight in Riyadh (UTC+3, converted with `zoneinfo`) is 21:00 UTC on the previous day.
2. The API returns whole UTC days, so the request starts one UTC day earlier.
3. The collector then keeps only the hours inside the window. The last kept hour is 20:00 UTC, which is 23:00 local time on 13 Dhu al-Hijjah.
4. Every timestamp is stored in UTC (`+00:00`). The season CSV also gives `timestamp_riyadh` (`+03:00`) for display.

## 2. Request

- **Endpoint:** `https://archive-api.open-meteo.com/v1/archive`
- **Parameters:** `hourly=temperature_2m,relative_humidity_2m`, `timezone=GMT`, `models=era5_land`, `cell_selection=land`, and the representative point of each site.
- **Units in every response:** `°C`, `%`, `iso8601`, with `utc_offset_seconds = 0`.

## 3. Data quality (from `data/samples/hajj_<season>_era5_land_quality_report.json`)

| Season | Site | API hours | Hours in window | Expected | Complete | Missing T / RH | Invalid T / RH | Duplicates |
|---|---|---|---|---|---|---|---|---|
| 1444 | Mina | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1444 | Muzdalifah | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1444 | Arafat | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1445 | Mina | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1445 | Muzdalifah | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1445 | Arafat | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1446 | Mina | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1446 | Muzdalifah | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |
| 1446 | Arafat | 168 | 144 | 144 | yes | 0 / 0 | 0 / 0 | 0 |

Total: 1,296 hourly records, all valid. Failures: none.

Consistency check: the 1446 Mina ERA5-Land values are identical (144 of 144 shared hours) to the independent Task 1.2 experiment request.

## 4. Grid cells (ERA5-Land, the same in all three seasons)

| Site | Requested point | Grid cell centre | Distance | Elevation used for downscaling |
|---|---|---|---|---|
| Mina | 21.413333, 39.893889 | 21.400002, 39.90001 | 1.61 km | 351 m |
| Muzdalifah | 21.367778, 39.942500 | **21.400002, 39.90001** | 5.67 km | 313 m |
| Arafat | 21.353611, 39.978889 | 21.400002, 40.0 | 5.60 km | 304 m |

**Mina and Muzdalifah share one ERA5-Land grid cell** (`sites_sharing_a_grid_cell: [["mina", "muzdalifah"]]` in every report). Their values differ only because Open-Meteo adjusts each one to the elevation of the requested point (351 m vs 313 m):
- their mean temperatures differ by 0.25 °C;
- their humidity values are almost identical.

That difference is **not** an independent measurement of two places. Arafat has its own cell. ERA5-Land is delivered on a 0.1° grid (about 11 × 10 km at this latitude), with a native resolution of 9 km.

## 5. Preliminary comparison (descriptive, valid hours in the 6-day window)

From `data/samples/hajj_seasons_era5_land_summary.json`:

| Season | Site | T min | T mean | T max | RH min | RH mean | RH max | Max T on the Day of Arafah (local time) |
|---|---|---|---|---|---|---|---|---|
| 1444 (2023) | Mina | 28.4 | 34.82 | 44.0 | 9 | 21.99 | 38 | 43.4 °C at 13:00 |
| 1444 (2023) | Muzdalifah | 28.7 | 35.07 | 44.2 | 9 | 22.02 | 38 | 43.6 °C at 13:00 |
| 1444 (2023) | Arafat | 30.6 | 36.34 | 45.2 | 8 | 18.82 | 33 | 44.7 °C at 13:00 |
| 1445 (2024) | Mina | 29.1 | 35.37 | 42.3 | 15 | 32.57 | 62 | 41.4 °C at 14:00 |
| 1445 (2024) | Muzdalifah | 29.3 | 35.62 | 42.6 | 15 | 32.64 | 62 | 41.6 °C at 14:00 |
| 1445 (2024) | Arafat | 31.0 | 36.70 | 43.5 | 12 | 30.17 | 55 | 42.4 °C at 14:00 |
| 1446 (2025) | Mina | 24.9 | 34.11 | 42.5 | 6 | 22.50 | 50 | 40.8 °C at 14:00 |
| 1446 (2025) | Muzdalifah | 25.2 | 34.36 | 42.8 | 6 | 22.55 | 50 | 41.0 °C at 14:00 |
| 1446 (2025) | Arafat | 28.5 | 35.96 | 43.6 | 5 | 18.53 | 44 | 41.9 °C at 14:00 |

T in °C, RH in %.

Careful reading:
- Arafat has the highest mean temperature in every season, about 1.3–1.9 °C above Mina. Task 1.2 showed that differences between models are of a similar size (about 1–2 °C), so this pattern should be confirmed with the IFS comparison before it is presented as a finding.
- 1445 (2024) had clearly higher humidity: RH mean about 30–33 % against about 19–23 %.
- The seasons fall at different times of year (late June 2023, mid June 2024, early June 2025). Differences between seasons mix weather from year to year with the change in calendar date.

## 6. Files

| File | In Git | Content |
|---|---|---|
| `data/raw/open_meteo_historical_era5_land_<site>_<start>_<end>.json` (9 files, about 12 KB each) | no | Raw API responses with provenance metadata and the season window |
| `data/raw/hajj_<season>_era5_land_hourly.csv` (3 files, about 79 KB each) | no | 432 hourly records per season, with UTC and Riyadh timestamps |
| `data/samples/hajj_<season>_era5_land_quality_report.json` (3 files, about 5 KB each) | yes | Season quality reports |
| `data/samples/hajj_seasons_era5_land_summary.json` | yes | Statistics per season and site |
| `data/samples/hajj_1446_era5_land_arafah_day_sample.csv` (72 rows) | yes | Day of Arafah 1446, 24 local hours, 3 sites |

## 7. How to rerun

```powershell
.venv\Scripts\python.exe -m src.ingestion.open_meteo_historical --site all --season 1446 --model era5_land --report-dir data/samples
.venv\Scripts\python.exe -m src.ingestion.open_meteo_historical --site all --season 1445 --model era5_land --report-dir data/samples
.venv\Scripts\python.exe -m src.ingestion.open_meteo_historical --site all --season 1444 --model era5_land --report-dir data/samples
.venv\Scripts\python.exe -m scripts.summarize_hajj_seasons
```

The exit code is 0 only if every site is complete and nothing failed. A rerun overwrites the files with a new `retrieved_at_utc`. The values should be identical unless the provider revises its data.

## 8. Still missing before historical collection is complete

1. ECMWF IFS comparison runs for the same three seasons (`--model ecmwf_ifs`). The code supports them, but they have not been collected yet.
2. One official SPA announcement URL per season, opened in a browser and recorded.
3. Loading into PostgreSQL (Member 2): UPSERT key decision, `hajj_seasons` table.
4. Run logging (`ingestion_runs`) and a scheduler (later phases).
5. A decision on whether to add more seasons (for example 1447 AH, 2026).
