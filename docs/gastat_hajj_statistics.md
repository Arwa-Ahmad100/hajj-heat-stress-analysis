# Task 1.6: Official Hajj statistics (GASTAT)

> **Status:** TESTED offline: `.venv\Scripts\python.exe -m pytest` gave 284 passed. Live run on 2026-12-01: 6 official sources downloaded; all 15 values reached **metric context verified** (section 4), and all quality checks passed. These are **seasonal national totals**. They are not hourly counts, not counts per site, and not crowd density.

## 1. Official sources (checked 2026-12-01)

| Source id | Season | Document | Type | Publication date shown | URL |
|---|---|---|---|---|---|
| `gastat_news_1444` | 1444 AH / 2023 | Total Number of Pilgrims in 1444 H Reaches (1,845,045) | GASTAT news release (HTML) | not shown on the page | https://stats.gov.sa/en/w/total-number-of-pilgrims-in-1444-h-reaches-1-845-045- |
| `gastat_publication_2023_ar` | 1444 AH / 2023 | Hajj Statistics 2023 (Arabic publication, file `Hajj Statistics 2023 AR.pdf`, PDF created 2024-04-01) | official publication (PDF, Arabic) | not used | https://www.stats.gov.sa/documents/20117/2435259/Hajj%2BStatistics%2B2023%2BAR.pdf/0d325c6b-1b0b-13a6-2aaf-7cb31a050d5c |
| `gastat_news_1445` | 1445 AH / 2024 | GASTAT: Total number of pilgrims in 1445 H Hajj season is 1,833,164 | news release (HTML) | 15-06-2024 | https://stats.gov.sa/en/w/gastat-total-number-of-pilgrims-in-1445-h-hajj-season-is-1-833-164 |
| `gastat_publication_2024` | 1445 AH / 2024 | Hajj Statistics Publication 2024 | official publication (PDF, with a "Statistical indicators" table) | not used | https://www.stats.gov.sa/documents/20117/2067030/Hajj+Statistics+Publication+2024EN.pdf/ee9e1b69-731b-9976-b394-e24ec4bf6f72 |
| `gastat_news_1446` | 1446 AH / 2025 | GASTAT: Total number of pilgrims performing Hajj 1446H (2025) reaches (1,673,230) | news release (HTML) | 05-06-2025 | https://www.stats.gov.sa/en/w/news/49 |
| `gastat_report_1446` | 1446 AH / 2025 | General Statistics for Hajj 1446H/2025 (executive summary) | official report (PDF) | not used | https://www.stats.gov.sa/documents/d/guest/hajj-report-1446h-en-1- |

Formats checked:
- **No official XLSX or CSV file** was found for seasons 1444–1446. GASTAT publishes news releases and PDF publications.
- **No documented REST API** was found for Hajj statistics.
- **The Saudi Open Data Portal** (open.data.gov.sa) returned no GASTAT Hajj dataset in our search.

Other publication links checked:
- The old 1444 publication links at `stats.gov.sa/sites/default/files/Hajj Statistics 2023 EN.pdf` (and `... AR.pdf`) return **HTTP 404**.
- The Arabic 1444 publication **is** available at the `documents/20117/2435259/...` URL above (HTTP 200, a valid PDF, 160,149 bytes, SHA-256 `d86e5dd5…0b18c`, checked 2026-12-01). It is identified as the 1444 publication by:
  - its official file name, `Hajj Statistics 2023 AR`;
  - the markers `1444` and `2023` in its text;
  - all five values, which appear in it and are identical to the 1444 release, together with the release's arrival figures (1,593,271; 60,813; 6,831) and the Makkah Route figure (242,272).

  Its Arabic labels are **not readable** in the PDF text layer, so it can confirm numeric presence only (section 4).
- Not used: `Hajj Statistics Publication 2025` (PDF). The key numbers are not in its text layer (only the male and female counts are), so it cannot be checked automatically. The 1446 executive report is used instead.

## 2. Indicators collected

Only indicators that are published for **all three seasons**, with the same meaning, are collected:

| `metric_code` | Definition (GASTAT wording) | Unit |
|---|---|---|
| `total_pilgrims` | Total number of internal and external pilgrims in the Hajj season | pilgrims (persons) |
| `internal_pilgrims` | "Citizens or residents of the Kingdom who perform Hajj" in the season | pilgrims |
| `external_pilgrims` | "Individuals who arrived from outside the Kingdom to perform Hajj" in the season | pilgrims |
| `male_pilgrims` | Male pilgrims, internal and external | pilgrims |
| `female_pilgrims` | Female pilgrims, internal and external | pilgrims |

The definitions are quoted from the 1446 report (Scope and Coverage). The 1444 and 1445 releases use the same split: "internal pilgrims … citizens and residents" and "external pilgrims arriving from various ports".

- **Temporal scope:** the whole Hajj season.
- **Geographic scope:** all pilgrims of the season in Saudi Arabia (`hajj_season_total_saudi_arabia`). There is **no split by Mina, Muzdalifah, or Arafat**.

Not collected:
- **Arrivals by air, land, or sea:** published, but not needed for heat-stress context. They revealed a source discrepancy (section 5).
- **Regional shares:** published only as percentages, and incompletely in some years.
- **Makkah Route beneficiaries:** not in the 1446 release.
- **Number of workers:** 1446 only.

## 3. Values

| Season | Total | Internal | External | Male | Female | Internal + external = total | Male + female = total |
|---|---|---|---|---|---|---|---|
| 1444 AH / 2023 | 1,845,045 | 184,130 | 1,660,915 | 969,694 | 875,351 | ✔ | ✔ |
| 1445 AH / 2024 | 1,833,164 | 221,854 | 1,611,310 | 958,137 | 875,027 | ✔ | ✔ |
| 1446 AH / 2025 | 1,673,230 | 166,654 | 1,506,576 | 877,841 | 795,389 | ✔ | ✔ |

Which sources confirm the values (automatic check):

| Source | Season marker | Values present (number) | Values with metric context |
|---|---|---|---|
| `gastat_news_1444` | ✔ | 5 of 5 | **5 of 5** |
| `gastat_publication_2023_ar` | ✔ | 5 of 5 | 0 of 5 (Arabic labels not readable) |
| `gastat_news_1445` | ✔ | 5 of 5 | **5 of 5** |
| `gastat_publication_2024` | ✔ | 5 of 5 | **5 of 5** (key-indicators table) |
| `gastat_news_1446` | ✔ | 5 of 5 | **5 of 5** |
| `gastat_report_1446` | ✔ | 5 of 5 | 1 of 5 (only the total has its label directly before the value) |

Result:
- **15 of 15 values are `metric_context_verified`.**
- 1445: two independent official documents link every value to its indicator.
- 1444 and 1446: one document does so for every value (the release), and a second document (the publication or report) contains every number.
- Pattern check on the real documents: each metric's phrase was tried with the other metrics' values of the same season. 60 swapped-value checks gave 0 false matches.

## 4. How the collector works

Code: `src/ingestion/gastat_hajj.py`. Reference values: `data/reference/gastat_hajj_official_values.csv`.

1. **Reference table.** The official values are kept in a 15-row table, with the source id of each value. This is the documented fallback because no machine-readable file exists.
2. **Download.** Every source document is downloaded again, with a User-Agent header and a timeout. Each file is saved in `data/raw/gastat/documents/` (not committed), with its SHA-256, HTTP status, and `retrieved_at_utc`, in `source_manifest.json`.
3. **Verification on three levels.** The documents are only searched for known values and phrases; nothing is scraped as a new value.

   | Level | What is checked | Recorded in |
   |---|---|---|
   | Numeric presence | The value, written `1,234,567`, occurs in the text of a source of the same season. HTML has its tags and scripts removed. For PDF, a minimal standard-library text layer is used, with spaces removed so that `1 , 8 3 3 , 1 6 4` reads as `1,833,164`. | `numeric_presence_sources` |
   | Season context | The source belongs to the season, and its text contains the Hijri year (for example `1445`). | `season_context_sources` |
   | Metric context | A **source-specific label phrase** occurs with this exact value, for example `number of female pilgrims stood at (875,027)` or, in the 2024 table, `TotalnumberoffemalepilgrimsPilgrim875,027`. The phrases are in `CONTEXT_PATTERNS`. They were written after reading each source; the automatic check confirms that they are still in the retrieved text with this value. | `metric_context_sources` |

   **Status per value:** the strongest level reached in a source that also passed the season check.
   - `metric_context_verified`.
   - `numeric_presence_only`: the number matches the source, but its link to the metric was not checked automatically. This gives a quality **warning** unless `human_review` records a person's check.
   - `not_found_in_retrieved_text`: a quality **issue**. The value is kept, never dropped or changed.

   A number found in a source is **not** a full automatic extraction of the metric. The values always come from the reference table.
4. **Normalization.** One record per season and metric (section 6).
5. **Quality checks:**
   - a unique key (season, metric, geographic scope);
   - non-negative integer values;
   - a unit is present;
   - every value comes from an official `stats.gov.sa` HTTPS URL;
   - every value is found in a source text;
   - all five metrics are present for all three seasons;
   - internal + external = total, and male + female = total;
   - the season's Gregorian year matches `hajj_seasons.py`.

   A failed identity is **reported, not corrected**.
6. **Idempotent output.** Records are upserted on (season, metric, scope), so a rerun replaces records and never duplicates them (tested).

Run (needs internet):
```powershell
.venv\Scripts\python.exe -m src.ingestion.gastat_hajj --report-dir data/samples
```

Offline rerun from the saved documents:
```powershell
.venv\Scripts\python.exe -m src.ingestion.gastat_hajj --offline
```

Outputs:
- `data/raw/gastat/gastat_hajj_statistics.csv` and `data/raw/gastat/gastat_hajj_quality_report.json` (local);
- committed copies in `data/samples/`.

## 5. Source discrepancies found, documented, and left unchanged

| Item | Source A | Source B | Note |
|---|---|---|---|
| 1445 external arrivals by sea | News release: **4,741** | Publication 2024: **4,714** | Only with 4,714 does air + land + sea (1,546,345 + 60,251 + 4,714) equal the 1,611,310 external pilgrims. The release seems to have swapped two digits. **Not part of our metrics.** |
| 1446 total in the release body | Body: "(1,673.230)" | Title and report: 1,673,230 | A typing error in the body (period instead of comma). The value is confirmed by the title and the report. |
| 1445 release, link label | Says "executive summary of Hajj statistics **1444** AH" | The link points to the 1445 report | Wrong label on GASTAT's page. Not used. |
| Data basis | 1444: administrative records "from all government and private entities concerned with serving pilgrims" | 1445 and 1446: administrative records from the **Ministry of Interior** | The method was refined between seasons. The totals keep the same definitions, but small changes in the method cannot be excluded. |

## 6. Seasonal statistics are not hourly weather

| | GASTAT statistics | Weather data |
|---|---|---|
| Grain | one value per season and metric | one value per site and hour |
| Place | all of Saudi Arabia for the season | a grid cell near each site |
| Time | the whole season | `timestamp_utc` or `valid_time_utc` |
| Nature | administrative counts | modeled values |
| `data_type` | `seasonal_statistic` | `historical` or `forecast` |

Rules (also in `docs/data_contract.md`):
- **Never** divide the total among Mina, Muzdalifah, and Arafat. No official split by site was found.
- **Never** attach the seasonal total to each hour as if that many pilgrims were present in that hour.
- `season_key` (`1444`, `1445`, `1446`) may be used only to put the seasonal context **next to** that season's heat results, for example "season 1445: 1,833,164 pilgrims; mean THI at Arafat …". It must not be used to compute crowd density or exposure per hour.
- The statistics are stored separately from weather records and forecast revisions.

## 7. Limitations

- The values are maintained by hand in a reference table. Automation only **confirms** them: numeric presence, season, and metric label. If GASTAT revises a figure or rewrites a release, the check falls back to `numeric_presence_only` or `not_found`, and a person must update the table or the phrases, with the source.
- The metric-context phrases are specific to each source. They are not a general text parser, and a new season needs its own phrases after its sources have been read.
- `human_review` is empty: no separate human review has been recorded yet. A team member can record one, for example "checked against PDF page 3 by Member X on date".
- 1444 and 1446 each have metric context from one document (the release). The second document confirms only the numbers: the 1444 one is in Arabic, and the 1446 report has an ambiguous layout.
- The PDF text extraction is minimal, uses the standard library only, and has no table parsing. It cannot read numbers drawn as graphics.
- The national totals include pilgrims at all sites. The number present at each site at any time is unknown.
- The sources were retrieved on 2026-12-01. The pages may move, as the 1444 PDF already has.
