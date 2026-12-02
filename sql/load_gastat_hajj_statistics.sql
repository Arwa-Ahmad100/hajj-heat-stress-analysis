-- Status: TESTED. 2026-12-01: 15 rows, totals_validation PASS for 1444, 1445, 1446; second run: still 15.
--         Also run in pgAdmin on 2026-12-01 by Member 2: 15 rows.
--         Environment: temporary PostgreSQL 19.0 (Postgres.app) instance, not the team database.
-- Hajj Heat Stress Analysis | GASTAT sample CSV loader
-- Source file: data/samples/gastat_hajj_statistics.csv (provided by Member 1)
-- 15 season-level statistics: five metrics for 1444, 1445, 1446 AH.
-- Use ONLY in the NEW database hajj_heat_stress_v2, after sql/hajj_schema.sql.
-- This file embeds the source CSV records; no filesystem path is needed in pgAdmin.
-- Source verification_status is copied from the CSV (not independently reverified here).
-- Seasonal totals are NOT hourly or per-site crowd counts.
-- Idempotent UPSERT: re-running updates matching season/metric/scope instead of duplicating.
-- Does NOT touch weather_readings or the old hajj_heat_stress database.

BEGIN;

INSERT INTO hajj_seasons (season_key, hijri_year, gregorian_year)
VALUES ('1444',1444,2023), ('1445',1445,2024), ('1446',1446,2025)
ON CONFLICT (season_key) DO NOTHING;

-- Guard against silently linking a season to a mismatched Hijri/Gregorian year.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM hajj_seasons
        WHERE (season_key = '1444' AND (hijri_year <> 1444 OR gregorian_year <> 2023))
           OR (season_key = '1445' AND (hijri_year <> 1445 OR gregorian_year <> 2024))
           OR (season_key = '1446' AND (hijri_year <> 1446 OR gregorian_year <> 2025))
    ) THEN
        RAISE EXCEPTION 'GASTAT load stopped: existing Hajj season year conflicts with the CSV';
    END IF;
END $$;

WITH incoming AS (
    SELECT * FROM jsonb_to_recordset($hajj_gastat$
[
  {
    "season_key": "1444",
    "season_hijri": 1444,
    "season_gregorian_year": 2023,
    "metric_code": "external_pilgrims",
    "metric_value": 1660915,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_news_1444",
    "source_url": "https://stats.gov.sa/en/w/total-number-of-pilgrims-in-1444-h-reaches-1-845-045-",
    "source_title": "Total Number of Pilgrims in 1444 H Reaches (1,845,045)",
    "source_kind": "news_release_html",
    "publication_date": null,
    "data_basis": "administrative records from government and private entities serving pilgrims",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1444"
    ],
    "numeric_presence_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "season_context_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:33.943238+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1444",
    "season_hijri": 1444,
    "season_gregorian_year": 2023,
    "metric_code": "female_pilgrims",
    "metric_value": 875351,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_news_1444",
    "source_url": "https://stats.gov.sa/en/w/total-number-of-pilgrims-in-1444-h-reaches-1-845-045-",
    "source_title": "Total Number of Pilgrims in 1444 H Reaches (1,845,045)",
    "source_kind": "news_release_html",
    "publication_date": null,
    "data_basis": "administrative records from government and private entities serving pilgrims",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1444"
    ],
    "numeric_presence_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "season_context_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:33.943238+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1444",
    "season_hijri": 1444,
    "season_gregorian_year": 2023,
    "metric_code": "internal_pilgrims",
    "metric_value": 184130,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_news_1444",
    "source_url": "https://stats.gov.sa/en/w/total-number-of-pilgrims-in-1444-h-reaches-1-845-045-",
    "source_title": "Total Number of Pilgrims in 1444 H Reaches (1,845,045)",
    "source_kind": "news_release_html",
    "publication_date": null,
    "data_basis": "administrative records from government and private entities serving pilgrims",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1444"
    ],
    "numeric_presence_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "season_context_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:33.943238+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1444",
    "season_hijri": 1444,
    "season_gregorian_year": 2023,
    "metric_code": "male_pilgrims",
    "metric_value": 969694,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_news_1444",
    "source_url": "https://stats.gov.sa/en/w/total-number-of-pilgrims-in-1444-h-reaches-1-845-045-",
    "source_title": "Total Number of Pilgrims in 1444 H Reaches (1,845,045)",
    "source_kind": "news_release_html",
    "publication_date": null,
    "data_basis": "administrative records from government and private entities serving pilgrims",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1444"
    ],
    "numeric_presence_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "season_context_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:33.943238+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1444",
    "season_hijri": 1444,
    "season_gregorian_year": 2023,
    "metric_code": "total_pilgrims",
    "metric_value": 1845045,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_news_1444",
    "source_url": "https://stats.gov.sa/en/w/total-number-of-pilgrims-in-1444-h-reaches-1-845-045-",
    "source_title": "Total Number of Pilgrims in 1444 H Reaches (1,845,045)",
    "source_kind": "news_release_html",
    "publication_date": null,
    "data_basis": "administrative records from government and private entities serving pilgrims",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1444"
    ],
    "numeric_presence_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "season_context_sources": [
      "gastat_news_1444",
      "gastat_publication_2023_ar"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:33.943238+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1445",
    "season_hijri": 1445,
    "season_gregorian_year": 2024,
    "metric_code": "external_pilgrims",
    "metric_value": 1611310,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_publication_2024",
    "source_url": "https://www.stats.gov.sa/documents/20117/2067030/Hajj+Statistics+Publication+2024EN.pdf/ee9e1b69-731b-9976-b394-e24ec4bf6f72",
    "source_title": "Hajj Statistics Publication 2024",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "numeric_presence_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "season_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:38.199609+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1445",
    "season_hijri": 1445,
    "season_gregorian_year": 2024,
    "metric_code": "female_pilgrims",
    "metric_value": 875027,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_publication_2024",
    "source_url": "https://www.stats.gov.sa/documents/20117/2067030/Hajj+Statistics+Publication+2024EN.pdf/ee9e1b69-731b-9976-b394-e24ec4bf6f72",
    "source_title": "Hajj Statistics Publication 2024",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "numeric_presence_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "season_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:38.199609+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1445",
    "season_hijri": 1445,
    "season_gregorian_year": 2024,
    "metric_code": "internal_pilgrims",
    "metric_value": 221854,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_publication_2024",
    "source_url": "https://www.stats.gov.sa/documents/20117/2067030/Hajj+Statistics+Publication+2024EN.pdf/ee9e1b69-731b-9976-b394-e24ec4bf6f72",
    "source_title": "Hajj Statistics Publication 2024",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "numeric_presence_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "season_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:38.199609+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1445",
    "season_hijri": 1445,
    "season_gregorian_year": 2024,
    "metric_code": "male_pilgrims",
    "metric_value": 958137,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_publication_2024",
    "source_url": "https://www.stats.gov.sa/documents/20117/2067030/Hajj+Statistics+Publication+2024EN.pdf/ee9e1b69-731b-9976-b394-e24ec4bf6f72",
    "source_title": "Hajj Statistics Publication 2024",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "numeric_presence_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "season_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:38.199609+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1445",
    "season_hijri": 1445,
    "season_gregorian_year": 2024,
    "metric_code": "total_pilgrims",
    "metric_value": 1833164,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_publication_2024",
    "source_url": "https://www.stats.gov.sa/documents/20117/2067030/Hajj+Statistics+Publication+2024EN.pdf/ee9e1b69-731b-9976-b394-e24ec4bf6f72",
    "source_title": "Hajj Statistics Publication 2024",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "numeric_presence_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "season_context_sources": [
      "gastat_news_1445",
      "gastat_publication_2024"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:38.199609+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1446",
    "season_hijri": 1446,
    "season_gregorian_year": 2025,
    "metric_code": "external_pilgrims",
    "metric_value": 1506576,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_report_1446",
    "source_url": "https://www.stats.gov.sa/documents/d/guest/hajj-report-1446h-en-1-",
    "source_title": "General Statistics for Hajj 1446H/2025 (executive summary)",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1446"
    ],
    "numeric_presence_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "season_context_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:40.906221+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1446",
    "season_hijri": 1446,
    "season_gregorian_year": 2025,
    "metric_code": "female_pilgrims",
    "metric_value": 795389,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_report_1446",
    "source_url": "https://www.stats.gov.sa/documents/d/guest/hajj-report-1446h-en-1-",
    "source_title": "General Statistics for Hajj 1446H/2025 (executive summary)",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1446"
    ],
    "numeric_presence_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "season_context_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:40.906221+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1446",
    "season_hijri": 1446,
    "season_gregorian_year": 2025,
    "metric_code": "internal_pilgrims",
    "metric_value": 166654,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_report_1446",
    "source_url": "https://www.stats.gov.sa/documents/d/guest/hajj-report-1446h-en-1-",
    "source_title": "General Statistics for Hajj 1446H/2025 (executive summary)",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1446"
    ],
    "numeric_presence_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "season_context_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:40.906221+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1446",
    "season_hijri": 1446,
    "season_gregorian_year": 2025,
    "metric_code": "male_pilgrims",
    "metric_value": 877841,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_report_1446",
    "source_url": "https://www.stats.gov.sa/documents/d/guest/hajj-report-1446h-en-1-",
    "source_title": "General Statistics for Hajj 1446H/2025 (executive summary)",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1446"
    ],
    "numeric_presence_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "season_context_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:40.906221+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  },
  {
    "season_key": "1446",
    "season_hijri": 1446,
    "season_gregorian_year": 2025,
    "metric_code": "total_pilgrims",
    "metric_value": 1673230,
    "unit": "pilgrims",
    "geographic_scope": "hajj_season_total_saudi_arabia",
    "temporal_scope": "whole Hajj season (not hourly, not daily)",
    "source": "gastat",
    "data_type": "seasonal_statistic",
    "source_id": "gastat_report_1446",
    "source_url": "https://www.stats.gov.sa/documents/d/guest/hajj-report-1446h-en-1-",
    "source_title": "General Statistics for Hajj 1446H/2025 (executive summary)",
    "source_kind": "publication_pdf",
    "publication_date": null,
    "data_basis": "administrative records from the Ministry of Interior",
    "verification_status": "metric_context_verified",
    "metric_context_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "numeric_presence_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "season_context_sources": [
      "gastat_news_1446",
      "gastat_report_1446"
    ],
    "human_review": null,
    "retrieved_at_utc": "2026-12-01T08:13:40.906221+00:00",
    "extraction_method": "reference table of official values; each value checked automatically against the retrieved source text (numeric presence, season marker, metric label phrase)"
  }
]
$hajj_gastat$::jsonb) AS r (
        season_key text, season_hijri integer, season_gregorian_year integer,
        metric_code text, metric_value bigint, unit text,
        geographic_scope text, temporal_scope text, source text, data_type text,
        source_id text, source_url text, source_title text, source_kind text,
        publication_date date, data_basis text, verification_status text,
        metric_context_sources jsonb, numeric_presence_sources jsonb,
        season_context_sources jsonb, human_review text,
        retrieved_at_utc timestamptz, extraction_method text
    )
)
INSERT INTO hajj_statistics (
    season_id, metric_code, metric_value, unit, geographic_scope, temporal_scope,
    source, data_type, official_source_id, source_url, source_title, source_kind,
    publication_date, data_basis, verification_status, metric_context_sources,
    numeric_presence_sources, season_context_sources, human_review,
    retrieved_at_utc, extraction_method
)
SELECT
    h.season_id, i.metric_code, i.metric_value, i.unit,
    i.geographic_scope, i.temporal_scope,
    i.source, i.data_type, i.source_id, i.source_url, i.source_title,
    i.source_kind, i.publication_date, i.data_basis, i.verification_status,
    i.metric_context_sources, i.numeric_presence_sources,
    i.season_context_sources, i.human_review, i.retrieved_at_utc,
    i.extraction_method
FROM incoming i
JOIN hajj_seasons h
    ON h.season_key = i.season_key
   AND h.hijri_year = i.season_hijri
   AND h.gregorian_year = i.season_gregorian_year
ON CONFLICT (season_id, metric_code, geographic_scope)
DO UPDATE SET
    metric_value = EXCLUDED.metric_value,
    unit = EXCLUDED.unit,
    temporal_scope = EXCLUDED.temporal_scope,
    source = EXCLUDED.source,
    data_type = EXCLUDED.data_type,
    official_source_id = EXCLUDED.official_source_id,
    source_url = EXCLUDED.source_url,
    source_title = EXCLUDED.source_title,
    source_kind = EXCLUDED.source_kind,
    publication_date = EXCLUDED.publication_date,
    data_basis = EXCLUDED.data_basis,
    verification_status = EXCLUDED.verification_status,
    metric_context_sources = EXCLUDED.metric_context_sources,
    numeric_presence_sources = EXCLUDED.numeric_presence_sources,
    season_context_sources = EXCLUDED.season_context_sources,
    -- Keep any human verification later entered directly into the database.
    human_review = COALESCE(NULLIF(EXCLUDED.human_review, ''), hajj_statistics.human_review),
    retrieved_at_utc = EXCLUDED.retrieved_at_utc,
    extraction_method = EXCLUDED.extraction_method;

COMMIT;

-- Expected: three rows; five metrics per season, PASS for each season.
SELECT
    h.hijri_year AS hajj_season,
    MAX(CASE WHEN s.metric_code = 'total_pilgrims' THEN s.metric_value END) AS total_pilgrims,
    COUNT(*) AS metric_rows,
    CASE
        WHEN COUNT(*) = 5
         AND MAX(CASE WHEN s.metric_code = 'internal_pilgrims' THEN s.metric_value END)
           + MAX(CASE WHEN s.metric_code = 'external_pilgrims' THEN s.metric_value END)
           = MAX(CASE WHEN s.metric_code = 'total_pilgrims' THEN s.metric_value END)
         AND MAX(CASE WHEN s.metric_code = 'male_pilgrims' THEN s.metric_value END)
           + MAX(CASE WHEN s.metric_code = 'female_pilgrims' THEN s.metric_value END)
           = MAX(CASE WHEN s.metric_code = 'total_pilgrims' THEN s.metric_value END)
        THEN 'PASS'
        ELSE 'CHECK'
    END AS totals_validation
FROM hajj_statistics s
JOIN hajj_seasons h ON h.season_id = s.season_id
WHERE h.hijri_year IN (1444, 1445, 1446)
  AND s.source = 'gastat'
  AND s.geographic_scope = 'hajj_season_total_saudi_arabia'
GROUP BY h.hijri_year
ORDER BY h.hijri_year;
