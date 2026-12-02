"""Run the data pipeline on a fixed schedule (Member 3, Stage 2 orchestration).

Status: WRITTEN, tested by tests/test_scheduler.py (offline: fake steps, fake clock).
        Live run: NOT STARTED (needs internet, and PostgreSQL for the database steps).

One run ("tick") does these steps in order. Each step is isolated: if one fails, the error is
recorded and the next step still runs, so a network failure does not stop THI from being
refreshed, and the scheduler keeps going to the next tick.

    1. collect_forecasts   src.ingestion.open_meteo_forecast.collect (Member 1) for all three
                           sites. Raw responses go to data/raw/open_meteo_forecast and only new
                           or changed values are appended to the revision store in data/state.
    2. load_forecasts      src.processing.load_forecasts (Member 3): new revision lines from
                           data/state/forecast_revisions.jsonl into forecast_revisions
                           (ON CONFLICT DO NOTHING). THI for forecasts is the view
                           latest_forecast_thi (sql/migrations/002_forecast_thi_view.sql).
                           Skipped (with the reason) when DATABASE_URL is not set.
    3. store_thi           src.processing.store_thi (Member 3): THI for every valid reading in
                           weather_readings, idempotent UPSERT into heat_stress_results.
                           Skipped (with the reason) when DATABASE_URL is not set.

Every run appends one JSON line to data/state/scheduler_runs.jsonl (not in Git): start and end
time in UTC, and the outcome and summary of each step.

Timing:
    - Interval: COLLECTION_INTERVAL_MINUTES (.env.example), default 60. Allowed: 15 to 1440.
      The step requirement asks for every hour or every 15 minutes; the forecast API itself is
      updated every 6 hours (docs/forecast_collection.md), and one run makes 3 forecast and up to
      6 metadata requests, far below the free limits (600/min, 5,000/hour, 10,000/day).
    - Runs start on interval boundaries in UTC plus an offset (default 5 minutes), for example
      00:05, 01:05, ... with 60 minutes. Runs never overlap: the next start is always computed
      after the current run finishes, and a boundary missed during a long run is skipped.

Restart safety (task: "restart without duplicate records"):
    Nothing is kept in memory between runs. After a restart the next run reads the same
    revision store and database: identical forecast values write no revision (Member 1's
    RevisionStore), and store_thi leaves unchanged THI rows untouched. Stop with Ctrl+C or
    SIGTERM (docker stop): the current step finishes first, then the scheduler exits.

Command line (from the repository root):
    python -m src.processing.scheduler            # run forever, every interval
    python -m src.processing.scheduler --once     # one run, then exit (exit code 1 if a step failed)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger("scheduler")

DEFAULT_INTERVAL_MINUTES = 60
MIN_INTERVAL_MINUTES = 15
MAX_INTERVAL_MINUTES = 24 * 60
DEFAULT_OFFSET_MINUTES = 5
RUN_LOG = Path("data/state/scheduler_runs.jsonl")


class SchedulerConfigError(ValueError):
    """The interval or offset is outside the allowed range."""


class StepSkipped(Exception):
    """Raised by a step that cannot run yet; the reason is recorded, it is not an error."""


@dataclass(frozen=True)
class Step:
    name: str
    run: Callable[[], Dict[str, Any]]


# ---------------------------------------------------------------- timing


def interval_from_env(env: Optional[Dict[str, str]] = None) -> int:
    raw = (os.environ if env is None else env).get("COLLECTION_INTERVAL_MINUTES") or str(DEFAULT_INTERVAL_MINUTES)
    try:
        minutes = int(raw)
    except ValueError:
        raise SchedulerConfigError(f"COLLECTION_INTERVAL_MINUTES must be a whole number, got {raw!r}") from None
    return check_interval(minutes)


def check_interval(minutes: int) -> int:
    if not MIN_INTERVAL_MINUTES <= minutes <= MAX_INTERVAL_MINUTES:
        raise SchedulerConfigError(
            f"interval must be {MIN_INTERVAL_MINUTES}-{MAX_INTERVAL_MINUTES} minutes, got {minutes}"
        )
    return minutes


def next_run_time(now: datetime, interval_minutes: int, offset_minutes: int = DEFAULT_OFFSET_MINUTES) -> datetime:
    """First boundary strictly after `now`: midnight UTC + k * interval + offset."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if not 0 <= offset_minutes < interval_minutes:
        raise SchedulerConfigError(f"offset must be 0-{interval_minutes - 1} minutes, got {offset_minutes}")
    now = now.astimezone(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    step = timedelta(minutes=interval_minutes)
    first = day_start + timedelta(minutes=offset_minutes)
    if now < first:
        return first
    k = int((now - first) // step) + 1
    candidate = first + k * step
    # A boundary never crosses into the next day unevenly: restart the grid at midnight.
    next_day_first = day_start + timedelta(days=1, minutes=offset_minutes)
    return min(candidate, next_day_first)


# ---------------------------------------------------------------- one run


def run_once(steps: List[Step], clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> Dict[str, Any]:
    """Run every step once, in order. Never raises because of a step; returns the run record."""
    started = clock()
    record: Dict[str, Any] = {"started_at_utc": started.isoformat(), "steps": {}}
    for step in steps:
        try:
            summary = step.run()
            record["steps"][step.name] = {"status": "ok", "summary": summary}
            log.info("%s: ok", step.name)
        except StepSkipped as reason:
            record["steps"][step.name] = {"status": "skipped", "reason": str(reason)}
            log.info("%s: skipped (%s)", step.name, reason)
        except Exception as exc:  # isolate the step; the next one still runs
            record["steps"][step.name] = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            log.error("%s: failed: %s: %s", step.name, type(exc).__name__, exc)
    record["finished_at_utc"] = clock().isoformat()
    record["ok"] = all(s["status"] != "failed" for s in record["steps"].values())
    return record


def append_run_log(record: Dict[str, Any], path: Path = RUN_LOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


# ---------------------------------------------------------------- the real steps


def collect_forecasts_step() -> Dict[str, Any]:
    from src.ingestion import open_meteo_forecast as forecast
    from src.ingestion.locations import LOCATIONS

    report = forecast.collect(sorted(LOCATIONS), purpose="scheduled hourly collection")
    report_path = forecast.save_report(report, Path("data/raw/open_meteo_forecast"))
    if report["failures"]:
        raise RuntimeError(f"sites failed: {sorted(report['failures'])} (details: {report_path})")
    tracking = report.get("change_tracking", {})
    return {
        "run_id": report["run_id"],
        "hours_per_site": {k: v["hours"] for k, v in report["sites"].items()},
        "revisions_written": tracking.get("revisions_written"),
        "identical_to_previous_run": tracking.get("identical_to_previous_run"),
    }


def load_forecasts_step() -> Dict[str, Any]:
    from dataclasses import asdict

    if not os.environ.get("DATABASE_URL"):
        raise StepSkipped("DATABASE_URL is not set")
    from src.database.connection import connect
    from src.processing.load_forecasts import load_from_state_dir

    with connect() as conn:
        return asdict(load_from_state_dir(conn))


def store_thi_step() -> Dict[str, Any]:
    from dataclasses import asdict

    if not os.environ.get("DATABASE_URL"):
        raise StepSkipped("DATABASE_URL is not set")
    from src.database.connection import connect
    from src.processing.store_thi import store_thi

    with connect() as conn:
        return asdict(store_thi(conn))


def default_steps() -> List[Step]:
    return [
        Step("collect_forecasts", collect_forecasts_step),
        Step("load_forecasts", load_forecasts_step),
        Step("store_thi", store_thi_step),
    ]


# ---------------------------------------------------------------- loop


class _Stop:
    """Set by SIGINT / SIGTERM; the loop checks it between runs and while waiting."""

    def __init__(self) -> None:
        self.requested = False

    def __call__(self, signum, frame) -> None:
        log.info("stop requested (signal %s); finishing the current step", signum)
        self.requested = True


def run_forever(
    steps: List[Step],
    interval_minutes: int,
    offset_minutes: int = DEFAULT_OFFSET_MINUTES,
    run_log: Path = RUN_LOG,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    sleep: Callable[[float], None] = time.sleep,
    stop: Optional[_Stop] = None,
    max_runs: Optional[int] = None,
) -> int:
    """Run now, then on every boundary. Returns the number of runs done."""
    stop = stop or _Stop()
    runs = 0
    while not stop.requested:
        append_run_log(run_once(steps, clock), run_log)
        runs += 1
        if max_runs is not None and runs >= max_runs:
            break
        target = next_run_time(clock(), interval_minutes, offset_minutes)
        log.info("next run at %s UTC", target.isoformat())
        while not stop.requested:
            remaining = (target - clock()).total_seconds()
            if remaining <= 0:
                break
            sleep(min(remaining, 30))  # wake up regularly so a stop request is seen quickly
    return runs


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Hajj heat-stress pipeline on a schedule.")
    parser.add_argument("--once", action="store_true", help="run once and exit")
    parser.add_argument("--interval-minutes", type=int, default=None,
                        help=f"default: COLLECTION_INTERVAL_MINUTES or {DEFAULT_INTERVAL_MINUTES}")
    parser.add_argument("--offset-minutes", type=int, default=DEFAULT_OFFSET_MINUTES)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)sZ %(levelname)s %(name)s: %(message)s")
    logging.Formatter.converter = time.gmtime

    try:
        interval = check_interval(args.interval_minutes) if args.interval_minutes else interval_from_env()
        next_run_time(datetime.now(timezone.utc), interval, args.offset_minutes)  # validates the offset
    except SchedulerConfigError as exc:
        parser.error(str(exc))

    if args.once:
        record = run_once(default_steps())
        append_run_log(record)
        print(json.dumps(record, indent=2, ensure_ascii=False, default=str))
        return 0 if record["ok"] else 1

    stop = _Stop()
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    log.info("scheduler started: every %d min at +%d min (UTC)", interval, args.offset_minutes)
    run_forever(default_steps(), interval, args.offset_minutes, stop=stop)
    log.info("scheduler stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
