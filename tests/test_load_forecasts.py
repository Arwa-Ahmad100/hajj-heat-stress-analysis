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

from src.ingestion.forecast_revisions import RevisionStore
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
