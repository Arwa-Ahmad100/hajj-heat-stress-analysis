"""Official Hajj statistics from GASTAT (General Authority for Statistics, Saudi Arabia).

Status: TESTED (tests/test_gastat_hajj.py, offline). Live run on 2026-12-01
(docs/gastat_hajj_statistics.md).

Why this design
    GASTAT publishes Hajj statistics as news releases (HTML) and PDF publications. No
    official XLSX/CSV file and no documented REST API were found for seasons 1444-1446
    (checked 2026-12-01). Automatic table extraction from these PDFs is not reliable, so:
      1. The official values are kept in a small reference table,
         data/reference/gastat_hajj_official_values.csv (season, metric, value, source id).
      2. This collector downloads every official source document again and stores it with
         its SHA-256 and retrieval time.
      3. Each value is checked at three levels (section "Verification levels" below).
      4. It writes normalized season-level records plus a quality report.

Verification levels (per value and source)
    numeric presence  the value, written 1,234,567, occurs in the source text.
    season context    the source belongs to the record's season and its text contains the
                      season marker (for example "1445").
    metric context    a source-specific label phrase links the value to the metric, for
                      example "number of female pilgrims stood at (875,027)". The phrases in
                      CONTEXT_PATTERNS were written after reading each source; the check
                      confirms that the phrase, with this exact value, is in the retrieved text.
                      Where labels cannot be read reliably (Arabic PDF text layer, or a layout
                      where the label-value order is ambiguous) no pattern is defined, and that
                      source can only give numeric presence.
    The record status is the strongest level reached in any source of its season:
        metric_context_verified > numeric_presence_only > not_found_in_retrieved_text.
    None of this is a full automatic extraction: the values come from the reference table.

What these numbers are NOT
    Seasonal national totals of pilgrims for the whole Hajj season. They are not hourly
    counts, not counts per site (Mina / Muzdalifah / Arafat), and not crowd density.

Run from the repository root (needs internet):
    .venv\\Scripts\\python.exe -m src.ingestion.gastat_hajj --report-dir data/samples
Offline, using documents already saved in data/raw/gastat/:
    .venv\\Scripts\\python.exe -m src.ingestion.gastat_hajj --offline
"""

import argparse
import csv
import hashlib
import html
import json
import logging
import re
import time
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

from src.ingestion import hajj_seasons

SOURCE_NAME = "gastat"
DATA_TYPE = "seasonal_statistic"
UNIT = "pilgrims"
GEOGRAPHIC_SCOPE = "hajj_season_total_saudi_arabia"
REFERENCE_CSV = Path("data/reference/gastat_hajj_official_values.csv")
USER_AGENT = "hajj-heat-stress-analysis (university data engineering project)"

METRICS = {
    "total_pilgrims": "Total number of pilgrims (internal + external) in the Hajj season",
    "internal_pilgrims": "Citizens or residents of the Kingdom who performed Hajj in the season",
    "external_pilgrims": "Individuals who arrived from outside the Kingdom to perform Hajj in the season",
    "male_pilgrims": "Male pilgrims, internal and external",
    "female_pilgrims": "Female pilgrims, internal and external",
}
CORE_METRICS = tuple(METRICS)

STATUS_CONTEXT = "metric_context_verified"
STATUS_PRESENCE = "numeric_presence_only"
STATUS_NOT_FOUND = "not_found_in_retrieved_text"

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Source:
    source_id: str
    season_hijri: int
    url: str
    title: str
    kind: str  # "news_release_html" or "publication_pdf"
    language: str
    publication_date: Optional[str]  # as shown on the source; None when not shown
    data_basis: str


SOURCES = {
    s.source_id: s for s in [
        Source("gastat_news_1444", 1444,
               "https://stats.gov.sa/en/w/total-number-of-pilgrims-in-1444-h-reaches-1-845-045-",
               "Total Number of Pilgrims in 1444 H Reaches (1,845,045)", "news_release_html", "en", None,
               "administrative records from government and private entities serving pilgrims"),
        Source("gastat_publication_2023_ar", 1444,
               "https://www.stats.gov.sa/documents/20117/2435259/Hajj%2BStatistics%2B2023%2BAR.pdf/"
               "0d325c6b-1b0b-13a6-2aaf-7cb31a050d5c",
               "Hajj Statistics 2023 (Arabic publication, file name 'Hajj Statistics 2023 AR')", "publication_pdf",
               "ar", None, "administrative records (as stated in the 1444 release)"),
        Source("gastat_news_1445", 1445,
               "https://stats.gov.sa/en/w/gastat-total-number-of-pilgrims-in-1445-h-hajj-season-is-1-833-164",
               "GASTAT: Total number of pilgrims in 1445 H Hajj season is 1,833,164", "news_release_html", "en",
               "2024-06-15", "administrative records from relevant government and private entities"),
        Source("gastat_publication_2024", 1445,
               "https://www.stats.gov.sa/documents/20117/2067030/Hajj+Statistics+Publication+2024EN.pdf/"
               "ee9e1b69-731b-9976-b394-e24ec4bf6f72",
               "Hajj Statistics Publication 2024", "publication_pdf", "en", None,
               "administrative records from the Ministry of Interior"),
        Source("gastat_news_1446", 1446, "https://www.stats.gov.sa/en/w/news/49",
               "GASTAT: Total number of pilgrims performing Hajj 1446H (2025) reaches (1,673,230)",
               "news_release_html", "en", "2025-06-05", "administrative records from the Ministry of Interior"),
        Source("gastat_report_1446", 1446, "https://www.stats.gov.sa/documents/d/guest/hajj-report-1446h-en-1-",
               "General Statistics for Hajj 1446H/2025 (executive summary)", "publication_pdf", "en", None,
               "administrative records from the Ministry of Interior"),
    ]
}

# Source-specific label phrases. "{v}" is replaced by the escaped value (1,234,567).
# HTML patterns run on whitespace-normalised text (case-insensitive); PDF patterns run on the
# whitespace-free text layer. Written after reading each source on 2026-12-01.
CONTEXT_PATTERNS: Dict[str, Dict[str, str]] = {
    "gastat_news_1444": {
        "total_pilgrims": r"total number of pilgrims for this year amounted to \({v}\)",
        "external_pilgrims": r"number of external pilgrims arriving from various ports was \({v}\)",
        "internal_pilgrims": r"number of internal pilgrims reached \({v}\) citizens and residents",
        "male_pilgrims": r"number of male pilgrims out of the general total number of internal and external "
                         r"pilgrims amounted to \({v}\)",
        "female_pilgrims": r"number of female pilgrims reached \({v}\)",
    },
    "gastat_news_1445": {
        "total_pilgrims": r"total number of pilgrims in 1445 H Hajj season is {v}",
        "external_pilgrims": r"with \({v}\) pilgrims arriving from outside the Kingdom",
        "internal_pilgrims": r"\({v}\) internal pilgrims, including citizens and residents",
        "male_pilgrims": r"total number of male pilgrims, both internal and external, amounted to \({v}\)",
        "female_pilgrims": r"total number of female pilgrims stood at \({v}\)",
    },
    "gastat_publication_2024": {  # "Key indicators of Hajj statistics" table: label, unit, value
        "total_pilgrims": r"TotalpilgrimsPilgrim{v}",
        "internal_pilgrims": r"TotalinternalpilgrimsPilgrim{v}",
        "external_pilgrims": r"TotalexternalpilgrimsPilgrim{v}",
        "male_pilgrims": r"TotalnumberofmalepilgrimsPilgrim{v}",
        "female_pilgrims": r"TotalnumberoffemalepilgrimsPilgrim{v}",
    },
    "gastat_news_1446": {
        "total_pilgrims": r"Total number of pilgrims performing Hajj 1446H \(2025\) reaches \({v}\)",
        "external_pilgrims": r"\({v}\) pilgrims arrived from outside the Kingdom",
        "internal_pilgrims": r"\({v}\) were citizens and residents pilgrims",
        "male_pilgrims": r"number of male pilgrims, both internal and external, reached \({v}\)",
        "female_pilgrims": r"number of female pilgrims totaled \({v}\)",
    },
    "gastat_report_1446": {
        # Only the total has its label directly before the value. Internal/external and
        # male/female labels are separated from their values (order-based layout), so those
        # values get numeric presence only from this source.
        "total_pilgrims": r"Totalnumberofpilgrimsin1446HHajjSeason{v}Pilgrims",
    },
    # gastat_publication_2023_ar: Arabic labels are not readable in the text layer -> no patterns.
}


class GastatError(Exception):
    """A source could not be retrieved or the data failed a structural check."""


# ---------------------------------------------------------------- reference values


def load_reference(path: Path = REFERENCE_CSV) -> List[Dict[str, Any]]:
    rows = []
    with Path(path).open(encoding="utf-8", newline="") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            try:
                rows.append({"season_hijri": int(r["season_hijri"]), "metric_code": r["metric_code"].strip(),
                             "metric_value": int(r["metric_value"]), "primary_source_id": r["primary_source_id"].strip()})
            except (KeyError, ValueError) as exc:
                raise GastatError(f"{path} line {i}: {exc}") from exc
    return rows


# ---------------------------------------------------------------- source text


def html_text(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace")
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", text, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))


def pdf_text(raw: bytes) -> str:
    """Rough text layer of a PDF: inflate Flate streams and keep the (...) string operands.

    Used ONLY to check known values and label phrases. It is not a table parser, and it
    returns nothing usable for numbers drawn as graphics or labels in unreadable encodings.
    """
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        try:
            data = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        parts = re.findall(rb"\((.*?)(?<!\\)\)", data)
        if parts:
            chunks.append(b"".join(parts).decode("latin-1", errors="replace"))
    return " ".join(chunks)


def searchable(text: str) -> str:
    """Remove whitespace and PDF language tags so '1 , 8 3 3 , 1 6 4' becomes '1,833,164'."""
    return re.sub(r"\s+", "", re.sub(r"(ar-SA|en-US|en-GB|ar-YE)", "", text))


def document_texts(source: Source, raw: bytes) -> Dict[str, str]:
    """'flat': whitespace-free text for numeric search; 'context': text the label patterns run on."""
    if source.kind == "news_release_html":
        readable = html_text(raw)
        return {"flat": searchable(readable), "context": readable}
    flat = searchable(pdf_text(raw))
    return {"flat": flat, "context": flat}


def fetch_sources(out_dir: Path, session: Optional[requests.Session] = None, timeout: float = 90.0,
                  sleep: Callable[[float], None] = time.sleep) -> Dict[str, Dict[str, Any]]:
    """Download every source document. Returns a manifest keyed by source_id."""
    out_dir.mkdir(parents=True, exist_ok=True)
    own = session is None
    http = session or requests.Session()
    manifest: Dict[str, Dict[str, Any]] = {}
    try:
        for i, s in enumerate(SOURCES.values()):
            if i:
                sleep(1.0)
            entry = {"url": s.url, "title": s.title, "kind": s.kind, "language": s.language,
                     "season_hijri": s.season_hijri, "publication_date": s.publication_date}
            try:
                r = http.get(s.url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
            except requests.RequestException as exc:
                manifest[s.source_id] = {**entry, "ok": False, "error": f"network error: {exc}"}
                continue
            ok = r.status_code == 200 and (s.kind != "publication_pdf" or r.content[:5] == b"%PDF-")
            entry.update({"ok": ok, "http_status": r.status_code, "content_type": r.headers.get("content-type"),
                          "bytes": len(r.content), "retrieved_at_utc": datetime.now(timezone.utc).isoformat()})
            if ok:
                path = out_dir / f"{s.source_id}.{'pdf' if s.kind == 'publication_pdf' else 'html'}"
                path.write_bytes(r.content)
                entry.update({"local_file": str(path), "sha256": hashlib.sha256(r.content).hexdigest()})
            else:
                entry["error"] = f"HTTP {r.status_code} or not the expected file type"
            manifest[s.source_id] = entry
    finally:
        if own:
            http.close()
    return manifest


def load_texts(manifest: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
    texts = {}
    for sid, entry in manifest.items():
        if sid in SOURCES and entry.get("ok") and entry.get("local_file") and Path(entry["local_file"]).exists():
            texts[sid] = document_texts(SOURCES[sid], Path(entry["local_file"]).read_bytes())
    return texts


# ---------------------------------------------------------------- verification


def _season_sources(texts: Dict[str, Dict[str, str]], season: int) -> List[str]:
    return sorted(sid for sid in texts if SOURCES[sid].season_hijri == season)


def verify_value(value: int, texts: Dict[str, Dict[str, str]], season: int) -> List[str]:
    """Numeric presence: sources of the same season whose text contains the value as 1,234,567."""
    needle = f"{value:,}"
    return [sid for sid in _season_sources(texts, season) if needle in texts[sid]["flat"]]


def verify_season(texts: Dict[str, Dict[str, str]], season: int) -> List[str]:
    """Sources of the season whose text contains the Hijri year marker (e.g. '1445')."""
    return [sid for sid in _season_sources(texts, season) if str(season) in texts[sid]["flat"]]


def verify_context(metric: str, value: int, texts: Dict[str, Dict[str, str]], season: int) -> List[str]:
    """Metric context: sources whose label phrase for this metric occurs with this exact value."""
    found = []
    for sid in _season_sources(texts, season):
        template = CONTEXT_PATTERNS.get(sid, {}).get(metric)
        if template is None:
            continue
        pattern = template.replace("{v}", re.escape(f"{value:,}"))
        flags = re.I if SOURCES[sid].kind == "news_release_html" else 0
        if re.search(pattern, texts[sid]["context"], flags):
            found.append(sid)
    return found


def verification_status(presence: List[str], context: List[str], season_ok: List[str]) -> str:
    if context and set(context) & set(season_ok):
        return STATUS_CONTEXT
    if presence:
        return STATUS_PRESENCE
    return STATUS_NOT_FOUND


# ---------------------------------------------------------------- normalization


def normalize(reference: List[Dict[str, Any]], texts: Dict[str, Dict[str, str]],
              manifest: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    records = []
    for r in reference:
        season = hajj_seasons.SEASONS.get(str(r["season_hijri"]))
        src = SOURCES.get(r["primary_source_id"])
        if src is None:
            raise GastatError(f"unknown source id {r['primary_source_id']!r}")
        presence = verify_value(r["metric_value"], texts, r["season_hijri"])
        context = verify_context(r["metric_code"], r["metric_value"], texts, r["season_hijri"])
        season_ok = verify_season(texts, r["season_hijri"])
        records.append({
            "season_key": str(r["season_hijri"]),
            "season_hijri": r["season_hijri"],
            "season_gregorian_year": season.day_of_arafah.year if season else None,
            "metric_code": r["metric_code"],
            "metric_definition": METRICS.get(r["metric_code"]),
            "metric_value": r["metric_value"],
            "unit": UNIT,
            "geographic_scope": GEOGRAPHIC_SCOPE,
            "temporal_scope": "whole Hajj season (not hourly, not daily)",
            "source": SOURCE_NAME,
            "data_type": DATA_TYPE,
            "source_id": src.source_id,
            "source_url": src.url,
            "source_title": src.title,
            "source_kind": src.kind,
            "publication_date": src.publication_date,
            "data_basis": src.data_basis,
            "verification_status": verification_status(presence, context, season_ok),
            "metric_context_sources": context,
            "numeric_presence_sources": presence,
            "season_context_sources": season_ok,
            "human_review": "",  # filled only when a person has reviewed the value against the source
            "retrieved_at_utc": manifest.get(src.source_id, {}).get("retrieved_at_utc"),
            "extraction_method": ("reference table of official values; each value checked automatically against "
                                  "the retrieved source text (numeric presence, season marker, metric label phrase)"),
        })
    return records


# ---------------------------------------------------------------- quality checks


def quality_checks(records: List[Dict[str, Any]], seasons=("1444", "1445", "1446")) -> Dict[str, Any]:
    issues: List[str] = []
    warnings: List[str] = []
    keys = [(r["season_key"], r["metric_code"], r["geographic_scope"]) for r in records]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    if duplicates:
        issues.append(f"duplicate (season, metric, scope): {duplicates}")
    for r in records:
        v = r["metric_value"]
        tag = f"{r['season_key']} {r['metric_code']}"
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            issues.append(f"{tag}: value must be a non-negative integer, got {v!r}")
        if not r.get("unit"):
            issues.append(f"{tag}: missing unit")
        if not r.get("source_url", "").startswith("https://") or "stats.gov.sa" not in r.get("source_url", ""):
            issues.append(f"{tag}: source is not an official stats.gov.sa URL")
        if r["metric_code"] not in METRICS:
            issues.append(f"{r['season_key']}: unknown metric {r['metric_code']}")
        status = r.get("verification_status")
        if status == STATUS_NOT_FOUND:
            issues.append(f"{tag}: value {v:,} not found in any retrieved source text")
        elif status == STATUS_PRESENCE and not r.get("human_review"):
            warnings.append(f"{tag}: numeric presence only; metric context not verified automatically "
                            "and no human review recorded")
        season = hajj_seasons.SEASONS.get(r["season_key"])
        if season and r["season_gregorian_year"] != season.day_of_arafah.year:
            issues.append(f"{r['season_key']}: Gregorian year {r['season_gregorian_year']} does not match the season")

    by_season: Dict[str, Dict[str, int]] = {}
    for r in records:
        by_season.setdefault(r["season_key"], {})[r["metric_code"]] = r["metric_value"]
    identities = {}
    for s in seasons:
        m = by_season.get(s, {})
        missing = [c for c in CORE_METRICS if c not in m]
        if missing:
            issues.append(f"{s}: missing core metrics {missing}")
            continue
        identities[s] = {
            "internal_plus_external_equals_total": m["internal_pilgrims"] + m["external_pilgrims"] == m["total_pilgrims"],
            "male_plus_female_equals_total": m["male_pilgrims"] + m["female_pilgrims"] == m["total_pilgrims"],
            "difference_internal_external": m["internal_pilgrims"] + m["external_pilgrims"] - m["total_pilgrims"],
            "difference_male_female": m["male_pilgrims"] + m["female_pilgrims"] - m["total_pilgrims"],
        }
        for name, ok in list(identities[s].items())[:2]:
            if not ok:
                issues.append(f"{s}: {name} is false (reported, values not changed)")
    statuses = [r.get("verification_status") for r in records]
    return {
        "records": len(records),
        "seasons": sorted(by_season),
        "metrics": sorted({r["metric_code"] for r in records}),
        "duplicate_keys": len(duplicates),
        "verification_counts": {s: statuses.count(s) for s in (STATUS_CONTEXT, STATUS_PRESENCE, STATUS_NOT_FOUND)},
        "identities": identities,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def source_coverage(records: List[Dict[str, Any]], texts: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
    """Per source: how many of its season's values it confirms by presence and by metric context."""
    out = {}
    for sid in sorted(texts):
        season = str(SOURCES[sid].season_hijri)
        recs = [r for r in records if r["season_key"] == season]
        out[sid] = {
            "season_marker_found": str(season) in texts[sid]["flat"],
            "values_present": sum(sid in r["numeric_presence_sources"] for r in recs),
            "values_with_metric_context": sum(sid in r["metric_context_sources"] for r in recs),
            "values_in_season": len(recs),
        }
    return out


def merge_records(existing: List[Dict[str, Any]], new: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Idempotent upsert on (season_key, metric_code, geographic_scope): a rerun replaces, never duplicates."""
    merged = {(r["season_key"], r["metric_code"], r["geographic_scope"]): r for r in existing}
    for r in new:
        merged[(r["season_key"], r["metric_code"], r["geographic_scope"])] = r
    return [merged[k] for k in sorted(merged)]


# ---------------------------------------------------------------- output

LIST_COLUMNS = ("metric_context_sources", "numeric_presence_sources", "season_context_sources")
CSV_COLUMNS = ["season_key", "season_hijri", "season_gregorian_year", "metric_code", "metric_value", "unit",
               "geographic_scope", "temporal_scope", "source", "data_type", "source_id", "source_url",
               "source_title", "source_kind", "publication_date", "data_basis", "verification_status",
               *LIST_COLUMNS, "human_review", "retrieved_at_utc", "extraction_method"]


def read_csv(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if "numeric_presence_sources" not in r:  # file from the earlier format: ignore, rebuild
                return []
            r["metric_value"] = int(r["metric_value"])
            r["season_hijri"] = int(r["season_hijri"])
            r["season_gregorian_year"] = int(r["season_gregorian_year"]) if r["season_gregorian_year"] else None
            for col in LIST_COLUMNS:
                r[col] = [x for x in r[col].split(";") if x]
            r["publication_date"] = r["publication_date"] or None
            rows.append(r)
    return rows


def write_csv(path: Path, records: List[Dict[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in records:
            w.writerow({**r, **{c: ";".join(r[c]) for c in LIST_COLUMNS},
                        "publication_date": r["publication_date"] or ""})
    return path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Collect and verify official GASTAT Hajj statistics.")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/gastat"))
    parser.add_argument("--out", type=Path, default=Path("data/raw/gastat/gastat_hajj_statistics.csv"))
    parser.add_argument("--report-dir", type=Path, default=None,
                        help="folder for a copy of the quality report and of the normalized CSV (e.g. data/samples)")
    parser.add_argument("--offline", action="store_true", help="use documents already saved by an earlier run")
    parser.add_argument("--reference", type=Path, default=REFERENCE_CSV)
    args = parser.parse_args(argv)
    logging.basicConfig(level="INFO", format="%(asctime)sZ %(levelname)s %(name)s: %(message)s")
    logging.Formatter.converter = time.gmtime

    manifest_path = args.raw_dir / "source_manifest.json"
    if args.offline:
        if not manifest_path.exists():
            parser.error(f"--offline needs {manifest_path} from an earlier online run")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = fetch_sources(args.raw_dir / "documents")
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for sid, e in manifest.items():
        log.info("%s: %s", sid, "ok" if e.get("ok") else e.get("error"))

    texts = load_texts(manifest)
    records = normalize(load_reference(args.reference), texts, manifest)
    records = merge_records(read_csv(args.out), records)
    write_csv(args.out, records)
    report = {"purpose": "GASTAT official Hajj statistics, seasons 1444-1446; seasonal totals, not hourly counts",
              "verification_levels": {
                  STATUS_CONTEXT: "value found with a source-specific metric label phrase, in a source of the season",
                  STATUS_PRESENCE: "value found as a number only; metric link not verified automatically",
                  STATUS_NOT_FOUND: "value not found in any retrieved source of the season"},
              "quality": quality_checks(records),
              "source_coverage": source_coverage(records, texts),
              "sources": {sid: {k: v for k, v in e.items() if k != "local_file"} for sid, e in manifest.items()}}
    report_dir = args.report_dir or args.raw_dir
    report_dir.mkdir(parents=True, exist_ok=True)
    if args.report_dir:
        write_csv(args.report_dir / "gastat_hajj_statistics.csv", records)  # small, publishable copy
    (report_dir / "gastat_hajj_quality_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                                                 encoding="utf-8")
    print(json.dumps({"quality": report["quality"], "source_coverage": report["source_coverage"]}, indent=2))
    return 0 if report["quality"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
