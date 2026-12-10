"""Tests for src/processing/scheduler.py (Member 3). Offline: fake steps and a fake clock."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from src.processing import scheduler as sch


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += timedelta(seconds=seconds)


# ---------------------------------------------------------------- timing


@pytest.mark.parametrize(
    "now, interval, expected",
    [
        (utc(2026, 12, 2, 18, 0), 60, utc(2026, 12, 2, 18, 5)),
        (utc(2026, 12, 2, 18, 5), 60, utc(2026, 12, 2, 19, 5)),   # exactly on a boundary -> next one
        (utc(2026, 12, 2, 18, 30), 60, utc(2026, 12, 2, 19, 5)),
        (utc(2026, 12, 2, 23, 30), 60, utc(2026, 12, 3, 0, 5)),   # crosses midnight
        (utc(2026, 12, 2, 18, 6), 15, utc(2026, 12, 2, 18, 20)),  # 18:05, 18:20, 18:35 ...
        (utc(2026, 12, 2, 0, 1), 60, utc(2026, 12, 2, 0, 5)),
    ],
)
def test_next_run_time(now, interval, expected):
    assert sch.next_run_time(now, interval) == expected


def test_next_run_time_converts_riyadh_time_to_utc():
    riyadh = timezone(timedelta(hours=3))
    assert sch.next_run_time(datetime(2026, 12, 2, 21, 30, tzinfo=riyadh), 60) == utc(2026, 12, 2, 19, 5)


def test_next_run_time_needs_timezone():
    with pytest.raises(ValueError):
        sch.next_run_time(datetime(2026, 12, 2, 18, 0), 60)


@pytest.mark.parametrize("value, expected", [(None, 60), ("15", 15), ("60", 60), ("1440", 1440)])
def test_interval_from_env(value, expected):
    env = {} if value is None else {"COLLECTION_INTERVAL_MINUTES": value}
    assert sch.interval_from_env(env) == expected


@pytest.mark.parametrize("value", ["5", "14", "1441", "hourly"])
def test_bad_interval_is_refused(value):
    with pytest.raises(sch.SchedulerConfigError):
        sch.interval_from_env({"COLLECTION_INTERVAL_MINUTES": value})


def test_offset_must_fit_inside_the_interval():
    with pytest.raises(sch.SchedulerConfigError):
        sch.next_run_time(utc(2026, 12, 2, 18, 0), 15, offset_minutes=15)


# ---------------------------------------------------------------- one run


def test_steps_run_in_order_and_a_failure_does_not_stop_the_next_step():
    calls = []

    def ok():
        calls.append("collect")
        return {"rows": 3}

    def broken():
        calls.append("load")
        raise ConnectionError("network down")

    def thi():
        calls.append("thi")
        return {"inserted": 0}

    record = sch.run_once([sch.Step("collect", ok), sch.Step("load", broken), sch.Step("thi", thi)])
    assert calls == ["collect", "load", "thi"]
    assert record["steps"]["collect"] == {"status": "ok", "summary": {"rows": 3}}
    assert record["steps"]["load"] == {"status": "failed", "error": "ConnectionError: network down"}
    assert record["steps"]["thi"]["status"] == "ok"
    assert record["ok"] is False


def test_skipped_step_is_recorded_and_is_not_a_failure():
    def waiting():
        raise sch.StepSkipped("no loader yet")

    record = sch.run_once([sch.Step("load", waiting)])
    assert record["steps"]["load"] == {"status": "skipped", "reason": "no loader yet"}
    assert record["ok"] is True


def test_store_thi_is_skipped_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(sch.StepSkipped):
        sch.store_thi_step()


def test_forecast_load_is_skipped_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    record = sch.run_once([sch.Step("load_forecasts", sch.load_forecasts_step)])
    assert record["steps"]["load_forecasts"] == {"status": "skipped", "reason": "DATABASE_URL is not set"}


def test_default_steps_order():
    assert [s.name for s in sch.default_steps()] == ["collect_forecasts", "load_forecasts", "store_thi"]


# ---------------------------------------------------------------- loop, run log and restart


def test_loop_runs_on_each_boundary_and_logs_every_run(tmp_path):
    clock = FakeClock(utc(2026, 12, 2, 18, 30))
    starts = []
    steps = [sch.Step("tick", lambda: starts.append(clock()) or {})]
    log_file = tmp_path / "runs.jsonl"

    runs = sch.run_forever(steps, 60, run_log=log_file, clock=clock, sleep=clock.sleep, max_runs=3)

    assert runs == 3
    assert starts == [utc(2026, 12, 2, 18, 30), utc(2026, 12, 2, 19, 5), utc(2026, 12, 2, 20, 5)]
    lines = [json.loads(x) for x in log_file.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 3 and all(line["ok"] for line in lines)


def test_a_long_run_skips_missed_boundaries_instead_of_overlapping(tmp_path):
    clock = FakeClock(utc(2026, 12, 2, 18, 0))
    starts = []

    def slow():
        starts.append(clock())
        clock.now += timedelta(minutes=70)  # the run itself takes longer than the interval
        return {}

    sch.run_forever([sch.Step("slow", slow)], 60, run_log=tmp_path / "r.jsonl",
                    clock=clock, sleep=clock.sleep, max_runs=2)
    # first run 18:00-19:10, so 19:05 is missed and the next run starts at 20:05
    assert starts == [utc(2026, 12, 2, 18, 0), utc(2026, 12, 2, 20, 5)]


def test_stop_request_ends_the_loop_while_waiting(tmp_path):
    clock = FakeClock(utc(2026, 12, 2, 18, 0))
    stop = sch._Stop()

    def sleep_then_stop(seconds):
        clock.sleep(seconds)
        stop(15, None)  # SIGTERM, as sent by `docker stop`

    runs = sch.run_forever([sch.Step("t", lambda: {})], 60, run_log=tmp_path / "r.jsonl",
                           clock=clock, sleep=sleep_then_stop, stop=stop)
    assert runs == 1


def test_restart_does_not_duplicate_records(tmp_path):
    """Two scheduler processes one after the other share only the stored state, as after a
    restart. With an idempotent step, the second process adds nothing."""
    store = {}  # stands for the revision store / database, which survive a restart

    def idempotent_load():
        new = {k: v for k, v in {"mina 18:00": 41.0, "arafat 18:00": 42.0}.items() if k not in store}
        store.update(new)
        return {"inserted": len(new)}

    log_file = tmp_path / "runs.jsonl"
    for _ in range(2):  # first process, then the restarted one
        clock = FakeClock(utc(2026, 12, 2, 18, 0))
        sch.run_forever([sch.Step("load", idempotent_load)], 60, run_log=log_file,
                        clock=clock, sleep=clock.sleep, max_runs=1)

    lines = [json.loads(x) for x in log_file.read_text(encoding="utf-8").splitlines()]
    assert [line["steps"]["load"]["summary"]["inserted"] for line in lines] == [2, 0]
    assert len(store) == 2
