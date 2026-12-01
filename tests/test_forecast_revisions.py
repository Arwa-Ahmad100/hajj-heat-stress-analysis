"""Offline tests for forecast change tracking (src/ingestion/forecast_revisions.py).

All data here is synthetic and only checks the tracking logic. Live repeated collections are
reported separately in docs/forecast_collection.md.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest

from src.ingestion.forecast_revisions import CorruptStoreError, RevisionStore, snapshot_fingerprint, value_fingerprint

UTC = timezone.utc
T0 = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)


def make_records(values, site="mina", model="ecmwf_ifs", start=T0):
    """values: list of (temperature, humidity) for consecutive hours."""
    return [
        {"location_key": site, "model": model, "source": "open-meteo-forecast", "data_type": "forecast",
         "valid_time_utc": start + timedelta(hours=i), "temperature_c": t, "relative_humidity_pct": h}
        for i, (t, h) in enumerate(values)
    ]


def at(hour):
    return datetime(2026, 12, 1, hour, 0, tzinfo=UTC)


# ---------- fingerprints ----------

def test_value_fingerprint_depends_only_on_values():
    assert value_fingerprint(30.1, 40) == value_fingerprint(30.1, 40)
    assert value_fingerprint(30.1, 40) != value_fingerprint(30.2, 40)
    assert value_fingerprint(30.1, 40) != value_fingerprint(30.1, 41)


def test_snapshot_fingerprint_ignores_retrieval_time_and_order():
    a = make_records([(30.0, 40), (31.0, 38)])
    b = list(reversed(make_records([(30.0, 40), (31.0, 38)])))
    for r in a:
        r["retrieved_at_utc"] = at(7)
    for r in b:
        r["retrieved_at_utc"] = at(13)
    assert snapshot_fingerprint(a) == snapshot_fingerprint(b)


def test_snapshot_fingerprint_changes_with_values():
    assert snapshot_fingerprint(make_records([(30.0, 40)])) != snapshot_fingerprint(make_records([(30.5, 40)]))


# ---------- first collection ----------

def test_first_collection_creates_revision_1_for_every_hour(tmp_path):
    store = RevisionStore(tmp_path)
    result = store.apply(make_records([(30.0, 40), (31.0, 38), (32.0, 35)]), "run-1", at(7), {"mina": "raw1.json"})
    assert result["first_observations"] == 3 and result["changed"] == 0 and result["unchanged"] == 0
    assert result["revisions_written"] == 3
    revs = store.revisions()
    assert [r["revision"] for r in revs] == [1, 1, 1]
    assert {r["change_type"] for r in revs} == {"first_observation"}
    assert all(r["previous_value_fingerprint"] is None and r["changed_fields"] == [] for r in revs)
    assert all(r["first_seen_at_utc"] == at(7).isoformat() and r["first_seen_run_id"] == "run-1" for r in revs)
    assert all(r["model_run_time_utc"] is None and r["data_type"] == "forecast" for r in revs)
    assert revs[0]["raw_file"] == "raw1.json"


# ---------- identical successive collections ----------

def test_identical_rerun_writes_no_revisions(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40), (31.0, 38)]), "run-1", at(7), {"mina": "raw1.json"})
    second = store.apply(make_records([(30.0, 40), (31.0, 38)]), "run-2", at(8), {"mina": "raw2.json"})
    assert second["revisions_written"] == 0
    assert second["unchanged"] == 2
    assert second["identical_to_previous_run"] is True
    assert second["previous_run_id"] == "run-1"
    assert len(store.revisions()) == 2
    assert len(store.runs()) == 2  # the rerun is still logged as a run, but not as a revision


# ---------- changed forecast values ----------

def test_changed_value_creates_next_revision_and_keeps_history(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40), (31.0, 38)]), "run-1", at(7), {"mina": "raw1.json"})
    result = store.apply(make_records([(30.0, 40), (31.4, 36)]), "run-2", at(13), {"mina": "raw2.json"})
    assert result["changed"] == 1 and result["unchanged"] == 1 and result["revisions_written"] == 1
    assert result["identical_to_previous_run"] is False
    assert result["changes"] == [{
        "location_key": "mina", "model": "ecmwf_ifs", "valid_time_utc": (T0 + timedelta(hours=1)).isoformat(),
        "changed_fields": ["temperature_c", "relative_humidity_pct"],
        "from": {"temperature_c": 31.0, "relative_humidity_pct": 38},
        "to": {"temperature_c": 31.4, "relative_humidity_pct": 36},
    }]
    history = [r for r in store.revisions() if r["valid_time_utc"] == (T0 + timedelta(hours=1)).isoformat()]
    assert [(r["revision"], r["temperature_c"], r["first_seen_run_id"]) for r in history] == [
        (1, 31.0, "run-1"), (2, 31.4, "run-2")]
    assert history[1]["previous_value_fingerprint"] == history[0]["value_fingerprint"]
    assert [r["change_type"] for r in history] == ["first_observation", "value_changed"]
    assert history[1]["changed_fields"] == ["temperature_c", "relative_humidity_pct"]
    assert history[1]["raw_file"] == "raw2.json"


def test_change_back_to_an_earlier_value_is_a_new_revision(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    store.apply(make_records([(30.5, 40)]), "run-2", at(7), {})
    third = store.apply(make_records([(30.0, 40)]), "run-3", at(13), {})
    assert third["changed"] == 1
    assert [r["revision"] for r in store.revisions()] == [1, 2, 3]


def test_humidity_only_change_is_detected(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    result = store.apply(make_records([(30.0, 41)]), "run-2", at(7), {})
    assert result["changed"] == 1
    assert result["changes"][0]["changed_fields"] == ["relative_humidity_pct"]
    assert store.revisions()[-1]["changed_fields"] == ["relative_humidity_pct"]


def test_later_collection_adds_new_valid_times(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40), (31.0, 38)]), "run-1", at(1), {})
    later = make_records([(31.0, 38), (32.0, 35)], start=T0 + timedelta(hours=1))
    result = store.apply(later, "run-2", at(7), {})
    assert result["unchanged"] == 1 and result["first_observations"] == 1 and result["changed"] == 0


# ---------- separation of keys ----------

def test_models_and_sites_are_tracked_separately(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)], model="ecmwf_ifs") + make_records([(29.0, 45)], model="ecmwf_ifs025"),
                "run-1", at(1), {})
    result = store.apply(make_records([(30.0, 40)], model="ecmwf_ifs") + make_records([(30.0, 40)], site="arafat"),
                         "run-2", at(7), {})
    assert result["unchanged"] == 1 and result["first_observations"] == 1 and result["changed"] == 0
    assert len(store.latest()) == 3


def test_duplicate_keys_in_one_collection_are_rejected(tmp_path):
    store = RevisionStore(tmp_path)
    records = make_records([(30.0, 40)]) + make_records([(30.5, 40)])
    with pytest.raises(ValueError, match="duplicate"):
        store.apply(records, "run-1", at(1), {})
    assert store.revisions() == [] and store.runs() == []


# ---------- missing values ----------

def test_missing_values_are_not_turned_into_revisions(tmp_path):
    store = RevisionStore(tmp_path)
    result = store.apply(make_records([(30.0, 40), (None, 38), (31.0, None)]), "run-1", at(1), {})
    assert result["skipped_missing_values"] == 2 and result["revisions_written"] == 1


# ---------- storage format ----------

def test_store_is_append_only_jsonl(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    first = store.revisions_path.read_text(encoding="utf-8")
    store.apply(make_records([(30.5, 40)]), "run-2", at(7), {})
    second = store.revisions_path.read_text(encoding="utf-8")
    assert second.startswith(first)
    assert all(json.loads(line) for line in second.splitlines())
    run = store.runs()[-1]
    assert "retrieved_at_utc" in run and "snapshot_fingerprint" in run and "model_run_time_utc" not in run


def test_temperature_only_change_is_detected(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    result = store.apply(make_records([(30.1, 40)]), "run-2", at(7), {})
    assert result["changed"] == 1 and result["changes"][0]["changed_fields"] == ["temperature_c"]


def test_full_history_is_kept(tmp_path):
    store = RevisionStore(tmp_path)
    for i, temp in enumerate([30.0, 30.4, 30.4, 29.9]):
        store.apply(make_records([(temp, 40)]), f"run-{i}", at(i + 1), {})
    history = store.history("mina", "ecmwf_ifs", T0)
    assert [(h["revision"], h["temperature_c"], h["change_type"]) for h in history] == [
        (1, 30.0, "first_observation"), (2, 30.4, "value_changed"), (3, 29.9, "value_changed")]


def test_retrieval_time_is_not_in_the_fingerprint_or_identity(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    store.apply(make_records([(30.0, 40)]), "run-2", at(20), {})
    rev = store.revisions()
    assert len(rev) == 1
    assert rev[0]["value_fingerprint"] == value_fingerprint(30.0, 40)
    assert rev[0]["first_seen_at_utc"] == at(1).isoformat()  # first sighting kept, not overwritten
    assert rev[0]["model_run_time_utc"] is None


# ---------- re-running and interrupted writes ----------

def test_same_run_id_applied_twice_writes_nothing_twice(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    again = store.apply(make_records([(30.5, 40)]), "run-1", at(1), {})
    assert again["already_applied"] is True and again["revisions_written"] == 0
    assert len(store.revisions()) == 1 and len(store.runs()) == 1


def test_crash_between_revisions_and_run_line_causes_no_duplicates(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40), (31.0, 38)]), "run-1", at(1), {})
    store.runs_path.unlink()  # simulate: revisions were written, the run line was not
    rerun = store.apply(make_records([(30.0, 40), (31.0, 38)]), "run-1", at(1), {})
    assert rerun["revisions_written"] == 0 and rerun["unchanged"] == 2
    assert len(store.revisions()) == 2


def test_interrupted_last_line_is_ignored_and_set_aside(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    fragment = '{"location_key": "mina", "model": "ecmwf_if'
    with store.revisions_path.open("a", encoding="utf-8") as f:
        f.write(fragment)  # write cut off, no newline
    assert len(store.revisions()) == 1  # reading ignores the fragment
    result = store.apply(make_records([(30.5, 40)]), "run-2", at(7), {})
    assert result["changed"] == 1
    lines = store.revisions_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and all(json.loads(line) for line in lines)
    assert (tmp_path / "forecast_revisions.jsonl.partial-1").read_text(encoding="utf-8") == fragment


def test_broken_line_in_the_middle_is_an_error(tmp_path):
    store = RevisionStore(tmp_path)
    store.apply(make_records([(30.0, 40)]), "run-1", at(1), {})
    content = store.revisions_path.read_text(encoding="utf-8")
    store.revisions_path.write_text("not json" + chr(10) + content, encoding="utf-8")
    with pytest.raises(CorruptStoreError, match="line 1"):
        store.revisions()


def test_naive_retrieval_time_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="timezone-aware"):
        RevisionStore(tmp_path).apply(make_records([(30.0, 40)]), "run-1", datetime(2026, 12, 1), {})
