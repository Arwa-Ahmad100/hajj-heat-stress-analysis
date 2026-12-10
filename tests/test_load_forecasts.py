"""Tests for src/processing/load_forecasts.py and the forecast THI view (Member 3).
Offline: a fake connection plays PostgreSQL's part; the view's formula is checked against
src.processing.calculate_thi by reading the SQL file.
"""

import re
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from src.ingestion.forecast_revisions import RevisionStore, value_fingerprint
from src.processing import load_forecasts as lf
from src.processing.store_thi import thi_rows

VIEW_SQL = Path("sql/migrations/002_forecast_thi_view.sql")


def revision(**overrides):
    row = {
        "location_key": "arafat", "model": "ecmwf_ifs", "valid_time_utc": "2026-12-02T18:00:00+00:00",
        "revision": 1, "change_type": "first_observation", "changed_fields": [],
        "temperature_c": 24.3, "relative_humidity_pct": 38.0, "value_fingerprint": "abc",
        "previous_value_fingerprint": None, "first_seen_at_utc": "2026-12-02T16:05:12+00:00",
        "first_seen_run_id": "forecast-ecmwf_ifs-20261202T160500Z", "raw_file": "data/raw/x.json",
        "model_run_time_utc": None, "data_type": "forecast", "source": "open-meteo-forecast",
    }
    row.update(overrides)
    return row


class FakeCursor:
    """Stores forecast_revisions rows by natural key, like the UNIQUE constraint."""

    def __init__(self, db):
        self.db = db
        self._result = None

    def execute(self, sql, params=None):
        if sql is lf.SELECT_LOCATIONS_SQL:
            self._result = [("mina", 1), ("muzdalifah", 2), ("arafat", 3)]
        elif sql is lf.ENSURE_SOURCE_SQL:
            self.db["sources"].setdefault(params, len(self.db["sources"]) + 10)
            self._result = None
        elif sql is lf.SELECT_SOURCE_SQL:
            self._result = [(self.db["sources"][params],)]
        elif sql is lf.INSERT_REVISION_SQL:
            key = (params[0], params[1], params[2], params[3])
            assert params[2].tzinfo is not None
            if key in self.db["rows"]:
                self._result = []              # ON CONFLICT DO NOTHING: no row returned
            else:
                self.db["rows"][key] = params
                self._result = [(len(self.db["rows"]),)]
        else:
            raise AssertionError(sql)

    def fetchall(self):
        return self._result

    def fetchone(self):
        return self._result[0] if self._result else None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConn:
    def __init__(self):
        self.db = {"sources": {}, "rows": {}}
        self.committed = {"sources": {}, "rows": {}}

    @contextmanager
    def transaction(self):
        snapshot = {"sources": dict(self.db["sources"]), "rows": dict(self.db["rows"])}
        try:
            yield
        except Exception:
            self.db = snapshot  # rollback
            raise

    def cursor(self):
        return FakeCursor(self.db)


# ---------------------------------------------------------------- loader


def test_new_revisions_are_inserted():
    conn = FakeConn()
    result = lf.load_forecast_revisions(conn, [revision(), revision(location_key="mina")])
    assert result == lf.ForecastLoadResult(lines=2, inserted=2, already_present=0)
    stored = conn.db["rows"][(3, 10, datetime(2026, 12, 2, 18, tzinfo=timezone.utc), 1)]
    assert stored[6] == 24.3 and stored[7] == 38.0


def test_loading_the_same_lines_twice_adds_nothing():
    conn = FakeConn()
    lines = [revision(), revision(revision=2, change_type="value_changed", temperature_c=25.0)]
    lf.load_forecast_revisions(conn, lines)
    again = lf.load_forecast_revisions(conn, lines)
    assert again == lf.ForecastLoadResult(lines=2, inserted=0, already_present=2)
    assert len(conn.db["rows"]) == 2


def test_only_new_lines_are_added_after_a_new_collection():
    conn = FakeConn()
    lf.load_forecast_revisions(conn, [revision()])
    result = lf.load_forecast_revisions(conn, [revision(), revision(revision=2, change_type="value_changed")])
    assert (result.inserted, result.already_present) == (1, 1)


@pytest.mark.parametrize(
    "bad, message",
    [
        ({"data_type": "historical"}, "expected 'forecast'"),
        ({"revision": 0}, "revision"),
        ({"valid_time_utc": None}, "missing"),
        ({"model_run_time_utc": "2026-12-02T00:00:00+00:00"}, "model_run_time_utc"),
    ],
)
def test_bad_line_stops_the_load_before_writing(bad, message):
    conn = FakeConn()
    with pytest.raises(lf.ForecastLoadError, match=message):
        lf.load_forecast_revisions(conn, [revision(), revision(**bad)])
    assert conn.db["rows"] == {}


def test_unknown_site_rolls_back_the_whole_load():
    conn = FakeConn()
    with pytest.raises(lf.ForecastLoadError, match="unknown location_key"):
        lf.load_forecast_revisions(conn, [revision(), revision(location_key="haram")])
    assert conn.db["rows"] == {}


def test_time_without_zone_is_refused():
    conn = FakeConn()
    with pytest.raises(lf.ForecastLoadError, match="no time zone"):
        lf.load_forecast_revisions(conn, [revision(valid_time_utc="2026-12-02T18:00:00")])


def test_reads_the_revision_store_written_by_the_collector(tmp_path):
    store = RevisionStore(tmp_path)
    store._append(store.revisions_path, [revision(), revision(location_key="mina")])
    conn = FakeConn()
    assert lf.load_from_state_dir(conn, tmp_path).inserted == 2


def test_empty_store_loads_nothing(tmp_path):
    assert lf.load_from_state_dir(FakeConn(), tmp_path) == lf.ForecastLoadResult()


def legacy_revision(**overrides):
    """A line as written before change_type and changed_fields existed (same fields as the collector)."""
    row = revision()
    row.pop("change_type")
    row.pop("changed_fields")
    row.update(overrides)
    if "value_fingerprint" not in overrides:
        row["value_fingerprint"] = value_fingerprint(row["temperature_c"], row["relative_humidity_pct"])
    return row


def test_legacy_initial_observation_is_stored_as_first_observation():
    conn = FakeConn()
    result = lf.load_forecast_revisions(conn, [legacy_revision()])
    assert result == lf.ForecastLoadResult(lines=1, inserted=1, already_present=0)
    stored = conn.db["rows"][(3, 10, datetime(2026, 12, 2, 18, tzinfo=timezone.utc), 1)]
    assert stored[4] == "first_observation"   # change_type
    assert stored[5] == []                    # changed_fields, the documented value for a first observation


def test_loading_legacy_lines_twice_is_idempotent():
    conn = FakeConn()
    lines = [legacy_revision(), legacy_revision(location_key="mina")]
    lf.load_forecast_revisions(conn, lines)
    again = lf.load_forecast_revisions(conn, lines)
    assert again == lf.ForecastLoadResult(lines=2, inserted=0, already_present=2)
    assert len(conn.db["rows"]) == 2


def test_legacy_and_modern_lines_load_together_and_modern_ones_are_untouched():
    conn = FakeConn()
    modern = revision(location_key="mina", revision=2, change_type="value_changed",
                      changed_fields=["temperature_c"], previous_value_fingerprint="abc")
    assert lf.normalize_legacy(modern, 1) is modern
    result = lf.load_forecast_revisions(conn, [legacy_revision(), modern])
    assert result == lf.ForecastLoadResult(lines=2, inserted=2, already_present=0)
    stored = conn.db["rows"][(1, 10, datetime(2026, 12, 2, 18, tzinfo=timezone.utc), 2)]  # mina = location 1
    assert stored[4] == "value_changed" and stored[5] == ["temperature_c"]


@pytest.mark.parametrize(
    "bad, message",
    [
        ({"revision": 2}, "revision is 2"),
        ({"revision": True}, "revision is True"),
        ({"previous_value_fingerprint": "abc"}, "previous_value_fingerprint is set"),
        ({"temperature_c": None}, "temperature_c is missing"),
        ({"first_seen_run_id": ""}, "first_seen_run_id is missing"),
        ({"model_run_time_utc": "2026-12-02T00:00:00+00:00"}, "model_run_time_utc is set"),
        ({"changed_fields": ["temperature_c"]}, "changed_fields is not empty"),
        ({"value_fingerprint": "0" * 64}, "does not match"),
        ({"first_seen_at_utc": "2026-12-02T16:05:12"}, "no time zone"),
    ],
)
def test_inconsistent_legacy_line_is_refused_and_nothing_is_written(bad, message):
    conn = FakeConn()
    with pytest.raises(lf.ForecastLoadError, match=message):
        lf.load_forecast_revisions(conn, [revision(), legacy_revision(**bad)])
    assert conn.db["rows"] == {}


def test_modern_line_with_unknown_change_type_is_refused():
    with pytest.raises(lf.ForecastLoadError, match="change_type"):
        lf.load_forecast_revisions(FakeConn(), [revision(change_type="bogus")])


def test_legacy_line_with_no_change_type_and_revision_two_is_refused_not_guessed():
    row = legacy_revision(revision=2, previous_value_fingerprint="abc")
    with pytest.raises(lf.ForecastLoadError, match="not a consistent legacy first observation"):
        lf.normalize_legacy(row, 7)


def test_loader_never_changes_the_jsonl_file(tmp_path):
    store = RevisionStore(tmp_path)
    store._append(store.revisions_path, [legacy_revision(), legacy_revision(location_key="mina")])
    before = store.revisions_path.read_bytes()
    lf.load_from_state_dir(FakeConn(), tmp_path)
    lf.load_from_state_dir(FakeConn(), tmp_path)
    assert store.revisions_path.read_bytes() == before
    assert all("change_type" not in r for r in store.revisions())


def test_refused_legacy_file_writes_nothing_and_keeps_the_file(tmp_path):
    store = RevisionStore(tmp_path)
    store._append(store.revisions_path, [legacy_revision(), legacy_revision(location_key="mina", revision=3)])
    before = store.revisions_path.read_bytes()
    conn = FakeConn()
    with pytest.raises(lf.ForecastLoadError):
        lf.load_from_state_dir(conn, tmp_path)
    assert conn.db["rows"] == {}
    assert store.revisions_path.read_bytes() == before


@pytest.mark.skipif(not Path("data/state/forecast_revisions.jsonl").exists(),
                    reason="local revision store not present on this machine")
def test_local_revision_store_loads_including_legacy_lines_and_is_idempotent():
    state = Path("data/state")
    count = len(RevisionStore(state).revisions())
    before = (state / "forecast_revisions.jsonl").read_bytes()
    conn = FakeConn()
    first = lf.load_from_state_dir(conn, state)
    second = lf.load_from_state_dir(conn, state)
    assert first.lines == count and first.inserted + first.already_present == count
    assert second == lf.ForecastLoadResult(lines=count, inserted=0, already_present=count)
    assert (state / "forecast_revisions.jsonl").read_bytes() == before


# ---------------------------------------------------------------- forecast THI view


def _view_formula(ta: Decimal, rh: Decimal) -> Decimal:
    """The SQL expression, evaluated with exact decimals as PostgreSQL NUMERIC does."""
    thi = ta - Decimal("0.55") * (1 - Decimal("0.01") * rh) * (ta - Decimal("14.5"))
    return thi.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def test_view_uses_the_same_formula_text_as_python():
    sql = VIEW_SQL.read_text(encoding="utf-8")
    expression = "f.temperature_c - 0.55 * (1 - 0.01 * f.relative_humidity_pct) * (f.temperature_c - 14.5)"
    assert expression in sql
    assert "BETWEEN 0 AND 100" in sql and "BETWEEN -89.2 AND 56.7" in sql


@pytest.mark.parametrize("ta", [Decimal(x) / 100 for x in range(1000, 5601, 137)])
@pytest.mark.parametrize("rh", [Decimal(x) for x in (0, 5, 9, 12, 38, 50, 77, 100)])
def test_view_formula_equals_python_thi(ta, rh):
    """Historical THI (store_thi, Python) and forecast THI (view, SQL) give the same 3 decimals."""
    python = thi_rows([(1, ta, rh)])[0][1]
    assert _view_formula(ta, rh) == python


def test_view_has_no_risk_categories():
    sql = VIEW_SQL.read_text(encoding="utf-8").lower()
    assert not re.search(r"\brisk_level\b|\bcategory\b", sql.split("begin;")[1])
