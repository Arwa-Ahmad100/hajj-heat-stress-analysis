"""Offline tests for src/ingestion/gastat_hajj.py.

Source texts here are short synthetic stand-ins that copy only the sentence structure of the
official GASTAT releases. They test the logic; the official values come from
data/reference/gastat_hajj_official_values.csv.
"""

import copy
import zlib
from pathlib import Path

import pytest
import requests

from src.ingestion import gastat_hajj as g

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "data" / "reference" / "gastat_hajj_official_values.csv"
REF = {(r["season_hijri"], r["metric_code"]): r["metric_value"] for r in g.load_reference(REFERENCE)}


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the real network")

    monkeypatch.setattr(requests.Session, "request", refuse)


def news_1445(values=None):
    v = {m: f"{REF[(1445, m)]:,}" for m in g.CORE_METRICS}
    v.update(values or {})
    return (f"GASTAT: Total number of pilgrims in 1445 H Hajj season is {v['total_pilgrims']} ... amounted to "
            f"({v['total_pilgrims']}) pilgrims, with ({v['external_pilgrims']}) pilgrims arriving from outside the "
            f"Kingdom through various entry points and ({v['internal_pilgrims']}) internal pilgrims, including citizens "
            f"and residents. ... the total number of male pilgrims, both internal and external, amounted to "
            f"({v['male_pilgrims']}) pilgrims, while the total number of female pilgrims stood at "
            f"({v['female_pilgrims']}) pilgrims.")


def html_texts(sid, text):
    return {sid: {"flat": g.searchable(text), "context": text}}


def all_season_texts():
    """Synthetic texts for all three seasons that satisfy the context patterns."""
    texts = {}
    for season, sid in ((1444, "gastat_news_1444"), (1445, "gastat_news_1445"), (1446, "gastat_news_1446")):
        parts = []
        for metric, template in g.CONTEXT_PATTERNS[sid].items():
            phrase = template.replace("{v}", f"{REF[(season, metric)]:,}").replace("\\(", "(").replace("\\)", ")")
            parts.append(phrase)
        texts.update(html_texts(sid, f"Hajj {season} H. " + " ... ".join(parts)))
    return texts


def records(texts=None):
    manifest = {sid: {"retrieved_at_utc": "2026-12-01T08:03:25+00:00"} for sid in g.SOURCES}
    return g.normalize(g.load_reference(REFERENCE), texts if texts is not None else all_season_texts(), manifest)


# ---------- reference table and sources ----------

def test_reference_table_has_three_seasons_and_five_metrics():
    ref = g.load_reference(REFERENCE)
    assert len(ref) == 15
    assert {r["season_hijri"] for r in ref} == {1444, 1445, 1446}
    assert {r["metric_code"] for r in ref} == set(g.CORE_METRICS)
    assert all(r["primary_source_id"] in g.SOURCES for r in ref)


def test_reference_totals_match_official_announcements():
    assert {s: REF[(s, "total_pilgrims")] for s in (1444, 1445, 1446)} == {1444: 1_845_045, 1445: 1_833_164,
                                                                           1446: 1_673_230}


def test_bad_reference_line_is_an_error(tmp_path):
    bad = tmp_path / "ref.csv"
    bad.write_text("season_hijri,metric_code,metric_value,primary_source_id\n1444,total_pilgrims,abc,x\n", encoding="utf-8")
    with pytest.raises(g.GastatError, match="line 2"):
        g.load_reference(bad)


def test_all_sources_are_official_https_gastat_urls():
    assert all(s.url.startswith("https://") and "stats.gov.sa" in s.url for s in g.SOURCES.values())


def test_1444_arabic_publication_is_registered_without_context_patterns():
    s = g.SOURCES["gastat_publication_2023_ar"]
    assert s.season_hijri == 1444 and s.language == "ar" and s.kind == "publication_pdf"
    assert "gastat_publication_2023_ar" not in g.CONTEXT_PATTERNS  # Arabic labels not machine-readable


def test_every_context_pattern_has_a_value_placeholder():
    for sid, patterns in g.CONTEXT_PATTERNS.items():
        assert sid in g.SOURCES
        for metric, template in patterns.items():
            assert metric in g.METRICS and template.count("{v}") == 1


# ---------- text extraction ----------

def test_searchable_joins_spaced_pdf_digits():
    assert g.searchable("1 , 8 3 3 , 1 6 4 pi l g r i m s en-US") == "1,833,164pilgrims"


def test_html_text_strips_tags_and_scripts():
    raw = b"<html><script>var x=999;</script><p>total of (1,673,230) pilgrims</p></html>"
    assert "1,673,230" in g.html_text(raw) and "999" not in g.html_text(raw)


def test_pdf_text_reads_flate_string_operands():
    stream = zlib.compress(b"BT (Total pilgrims) Tj (1,833,164) Tj ET")
    raw = b"%PDF-1.4\n1 0 obj<<>>stream\n" + stream + b"\nendstream"
    assert "1,833,164" in g.searchable(g.pdf_text(raw))


# ---------- the three verification levels ----------

def test_numeric_presence_only_counts_sources_of_the_same_season():
    texts = {**html_texts("gastat_news_1444", "(1,845,045)"), **html_texts("gastat_news_1445", "(1,845,045)")}
    assert g.verify_value(1_845_045, texts, 1444) == ["gastat_news_1444"]
    assert g.verify_value(1_845_045, texts, 1446) == []


def test_metric_context_links_value_to_its_label():
    texts = html_texts("gastat_news_1445", news_1445())
    assert g.verify_context("female_pilgrims", 875_027, texts, 1445) == ["gastat_news_1445"]
    assert g.verify_context("internal_pilgrims", 221_854, texts, 1445) == ["gastat_news_1445"]


def test_metric_context_rejects_a_value_under_the_wrong_label():
    texts = html_texts("gastat_news_1445", news_1445())
    # the male value is in the text, but not after the female label
    assert g.verify_value(958_137, texts, 1445) == ["gastat_news_1445"]
    assert g.verify_context("female_pilgrims", 958_137, texts, 1445) == []
    assert g.verify_context("external_pilgrims", 221_854, texts, 1445) == []


def test_metric_context_rejects_swapped_values_in_the_source():
    swapped = news_1445({"male_pilgrims": "875,027", "female_pilgrims": "958,137"})
    texts = html_texts("gastat_news_1445", swapped)
    assert g.verify_context("male_pilgrims", 958_137, texts, 1445) == []
    assert g.verify_context("female_pilgrims", 875_027, texts, 1445) == []


def test_pdf_table_pattern_needs_label_unit_and_value_together():
    flat = g.searchable("Total internal pilgrims Pilgrim 221,854 Total external pilgrims Pilgrim 1,611,310")
    texts = {"gastat_publication_2024": {"flat": flat, "context": flat}}
    assert g.verify_context("internal_pilgrims", 221_854, texts, 1445) == ["gastat_publication_2024"]
    assert g.verify_context("external_pilgrims", 221_854, texts, 1445) == []


def test_season_marker_check():
    texts = html_texts("gastat_news_1445", news_1445())
    assert g.verify_season(texts, 1445) == ["gastat_news_1445"]
    texts["gastat_news_1445"]["flat"] = texts["gastat_news_1445"]["flat"].replace("1445", "")
    assert g.verify_season(texts, 1445) == []


def test_status_levels():
    assert g.verification_status(["a"], ["a"], ["a"]) == g.STATUS_CONTEXT
    assert g.verification_status(["a"], [], ["a"]) == g.STATUS_PRESENCE
    assert g.verification_status(["a"], ["a"], []) == g.STATUS_PRESENCE  # context without a season marker
    assert g.verification_status([], [], []) == g.STATUS_NOT_FOUND


def test_value_found_only_as_a_number_gets_presence_status():
    # e.g. the Arabic 1444 PDF: numbers readable, labels not
    texts = all_season_texts()
    flat = g.searchable("1444 2023 184,130 1,660,915 1,845,045 969,694 875,351")
    texts.pop("gastat_news_1444")
    texts["gastat_publication_2023_ar"] = {"flat": flat, "context": flat}
    recs = [r for r in records(texts) if r["season_key"] == "1444"]
    assert {r["verification_status"] for r in recs} == {g.STATUS_PRESENCE}
    q = g.quality_checks(records(texts))
    assert q["passed"] and len(q["warnings"]) == 5 and q["verification_counts"][g.STATUS_PRESENCE] == 5


def test_typo_in_body_does_not_hide_the_value_when_title_has_it():
    # live 1446 news page: body says "(1,673.230)", title says "(1,673,230)"
    text = "Total number of pilgrims performing Hajj 1446H (2025) reaches (1,673,230) ... a total of (1,673.230) pilgrims"
    texts = html_texts("gastat_news_1446", text)
    assert g.verify_context("total_pilgrims", 1_673_230, texts, 1446) == ["gastat_news_1446"]


# ---------- normalization ----------

def test_normalized_record_fields():
    r = next(x for x in records() if x["season_key"] == "1445" and x["metric_code"] == "total_pilgrims")
    assert r["metric_value"] == 1_833_164 and r["unit"] == "pilgrims"
    assert r["season_gregorian_year"] == 2024
    assert r["geographic_scope"] == "hajj_season_total_saudi_arabia"
    assert r["temporal_scope"].startswith("whole Hajj season")
    assert r["data_type"] == "seasonal_statistic" and r["source"] == "gastat"
    assert r["source_id"] == "gastat_publication_2024" and r["source_url"].startswith("https://www.stats.gov.sa/")
    assert r["verification_status"] == g.STATUS_CONTEXT
    assert r["metric_context_sources"] == ["gastat_news_1445"] and r["season_context_sources"] == ["gastat_news_1445"]
    assert r["human_review"] == ""
    assert r["retrieved_at_utc"] == "2026-12-01T08:03:25+00:00"
    assert "location_key" not in r and "timestamp_utc" not in r  # never site-level or hourly


def test_publication_year_is_not_confused_with_season():
    for r in records():
        assert r["season_gregorian_year"] == {"1444": 2023, "1445": 2024, "1446": 2025}[r["season_key"]]
    assert g.SOURCES["gastat_publication_2024"].season_hijri == 1445  # "Publication 2024" is season 1445
    assert g.SOURCES["gastat_publication_2023_ar"].season_hijri == 1444


def test_unverified_value_is_flagged_not_dropped():
    texts = all_season_texts()
    for key in ("flat", "context"):
        texts["gastat_news_1444"][key] = texts["gastat_news_1444"][key].replace("1,845,045", "")
    recs = records(texts)
    bad = next(r for r in recs if r["season_key"] == "1444" and r["metric_code"] == "total_pilgrims")
    assert bad["verification_status"] == g.STATUS_NOT_FOUND and bad["metric_value"] == 1_845_045
    q = g.quality_checks(recs)
    assert not q["passed"] and any("not found" in i for i in q["issues"])


# ---------- quality checks ----------

def test_quality_checks_pass_on_reference_values():
    q = g.quality_checks(records())
    assert q["passed"] and q["records"] == 15 and q["duplicate_keys"] == 0
    assert q["verification_counts"] == {g.STATUS_CONTEXT: 15, g.STATUS_PRESENCE: 0, g.STATUS_NOT_FOUND: 0}
    for season in ("1444", "1445", "1446"):
        assert q["identities"][season]["internal_plus_external_equals_total"]
        assert q["identities"][season]["male_plus_female_equals_total"]


def test_duplicate_season_metric_is_reported():
    recs = records()
    q = g.quality_checks(recs + [copy.deepcopy(recs[0])])
    assert q["duplicate_keys"] == 1 and not q["passed"]


def test_negative_value_is_reported():
    recs = records()
    recs[0]["metric_value"] = -1
    assert any("non-negative" in i for i in g.quality_checks(recs)["issues"])


def test_identity_mismatch_is_reported_and_values_unchanged():
    recs = records()
    ext = next(r for r in recs if r["season_key"] == "1445" and r["metric_code"] == "external_pilgrims")
    ext["metric_value"] += 27
    q = g.quality_checks(recs)
    assert q["identities"]["1445"]["difference_internal_external"] == 27
    assert any("internal_plus_external_equals_total is false" in i for i in q["issues"])
    assert ext["metric_value"] == 1_611_337  # not silently corrected


def test_missing_core_metric_is_reported():
    recs = [r for r in records() if not (r["season_key"] == "1446" and r["metric_code"] == "female_pilgrims")]
    assert any("1446: missing core metrics ['female_pilgrims']" in i for i in g.quality_checks(recs)["issues"])


def test_non_official_source_is_reported():
    recs = records()
    recs[0]["source_url"] = "https://example.com/news"
    assert any("not an official" in i for i in g.quality_checks(recs)["issues"])


def test_source_coverage():
    texts = all_season_texts()
    cov = g.source_coverage(records(texts), texts)
    assert cov["gastat_news_1445"] == {"season_marker_found": True, "values_present": 5,
                                       "values_with_metric_context": 5, "values_in_season": 5}


# ---------- idempotent output ----------

def test_rerun_does_not_duplicate(tmp_path):
    path = tmp_path / "gastat.csv"
    g.write_csv(path, g.merge_records(g.read_csv(path), records()))
    g.write_csv(path, g.merge_records(g.read_csv(path), records()))
    rows = g.read_csv(path)
    assert len(rows) == 15
    assert {(r["season_key"], r["metric_code"]) for r in rows} == {(r["season_key"], r["metric_code"]) for r in records()}


def test_csv_roundtrip_keeps_types(tmp_path):
    r = g.read_csv(g.write_csv(tmp_path / "x.csv", records()))[0]
    assert isinstance(r["metric_value"], int) and isinstance(r["season_gregorian_year"], int)
    assert all(isinstance(r[c], list) for c in g.LIST_COLUMNS)


def test_old_format_csv_is_rebuilt_not_mixed(tmp_path):
    old = tmp_path / "old.csv"
    old.write_text("season_key,metric_code,metric_value,verified_in_sources\n1444,total_pilgrims,1845045,x\n",
                   encoding="utf-8")
    assert g.read_csv(old) == []


# ---------- fetching with a fake session ----------

class FakeResponse:
    def __init__(self, status, content, ctype):
        self.status_code, self.content = status, content
        self.headers = {"content-type": ctype}


class FakeSession:
    def __init__(self, broken=None):
        self.broken = broken or set()
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        sid = next(s.source_id for s in g.SOURCES.values() if s.url == url)
        if sid in self.broken:
            return FakeResponse(404, b"<html>not found</html>", "text/html")
        if g.SOURCES[sid].kind == "publication_pdf":
            return FakeResponse(200, b"%PDF-1.4 fake", "application/pdf")
        return FakeResponse(200, b"<html><p>(1,845,045)</p></html>", "text/html")

    def close(self):
        pass


def test_fetch_sources_saves_files_with_hash(tmp_path):
    session = FakeSession()
    manifest = g.fetch_sources(tmp_path, session=session, sleep=lambda s: None)
    assert set(manifest) == set(g.SOURCES) and all(e["ok"] for e in manifest.values())
    e = manifest["gastat_news_1444"]
    assert len(e["sha256"]) == 64 and Path(e["local_file"]).exists() and e["retrieved_at_utc"].endswith("+00:00")
    assert len(session.calls) == len(g.SOURCES)
    assert all(c["headers"] == {"User-Agent": g.USER_AGENT} and c["timeout"] == 90.0 for c in session.calls)


def test_fetch_sources_marks_404_and_non_pdf_as_failed(tmp_path):
    manifest = g.fetch_sources(tmp_path, session=FakeSession(broken={"gastat_publication_2024"}), sleep=lambda s: None)
    assert manifest["gastat_publication_2024"]["ok"] is False and "local_file" not in manifest["gastat_publication_2024"]


# ---------- committed sample ----------

SAMPLE = ROOT / "data" / "samples" / "gastat_hajj_statistics.csv"


@pytest.mark.skipif(not SAMPLE.exists(), reason="sample not created yet")
def test_committed_sample_is_consistent():
    rows = g.read_csv(SAMPLE)
    assert len(rows) == 15 and all(r["verification_status"] == g.STATUS_CONTEXT for r in rows)
    assert g.quality_checks(rows)["passed"]
