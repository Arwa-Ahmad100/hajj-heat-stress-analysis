"""End-to-end ingestion smoke test: are all collector outputs readable, valid, and load-ready?

Status: TESTED (tests/test_ingestion_smoke_test.py, offline). Run on 2026-12-01 against the local
outputs in data/raw and data/state (docs/data_collection_handoff.md).

This checks the DATA COLLECTION layer only. It does not create a database, run SQL, or load
anything. For each dataset it checks the fields and keys of docs/data_contract.md, then builds
the rows each proposed table would receive and checks that every foreign key resolves.

Inputs (all local; regenerate them with the commands in docs/data_collection_handoff.md):
    data/raw/hajj_<season>_era5_land_hourly.csv              historical, Open-Meteo ERA5-Land
    data/raw/nasa_power/hajj_<season>_nasa_power_hourly.csv  historical, NASA POWER MERRA-2
    data/raw/open_meteo_forecast/open_meteo_forecast_*.json  forecast snapshots (raw envelopes)
    data/state/forecast_revisions.jsonl, forecast_runs.jsonl forecast revision store
    data/raw/gastat/gastat_hajj_statistics.csv               GASTAT seasonal statistics

Run from the repository root (offline):
    .venv\\Scripts\\python.exe -m scripts.ingestion_smoke_test
Exit code 0 means every check passed.
"""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from src.ingestion import gastat_hajj, hajj_seasons
from src.ingestion import open_meteo_forecast as fc
from src.ingestion.locations import LOCATIONS
from src.processing import cross_source_comparison as cmp

UTC = timezone.utc
HISTORICAL_SOURCES = {
    "era5_land": ("open-meteo-historical", "era5_land", "hajj_{season}_era5_land_hourly.csv"),
    "nasa_power": ("nasa-power", "merra2", "nasa_power/hajj_{season}_nasa_power_hourly.csv"),
}


class Check:
    """Collects named pass/fail results."""

    def __init__(self) -> None:
        self.results: List[Dict[str, Any]] = []

    def __call__(self, name: str, ok: bool, detail: Any = None) -> bool:
        self.results.append({"check": name, "passed": bool(ok), **({"detail": detail} if detail is not None else {})})
        return bool(ok)

    @property
    def failed(self) -> List[Dict[str, Any]]:
        return [r for r in self.results if not r["passed"]]


def _utc(text: str) -> datetime:
    ts = datetime.fromisoformat(text)
    if ts.utcoffset() != timedelta(0):
        raise ValueError(f"not UTC: {text}")
    return ts


# ---------------------------------------------------------------- historical


def check_historical(rows: List[Dict[str, str]], season_key: str, source: str, model: str, check: Check,
                     label: str) -> List[Dict[str, Any]]:
    season = hajj_seasons.SEASONS[season_key]
    start, end = hajj_seasons.season_window_utc(season)
    expected = hajj_seasons.expected_hours(start, end)
    check(f"{label}: source and model identity", {(r["source"], r["model"]) for r in rows} == {(source, model)})
    check(f"{label}: data_type historical", {r["data_type"] for r in rows} == {"historical"})
    try:
        stamps = [_utc(r["timestamp_utc"]) for r in rows]
        check(f"{label}: timestamps are UTC (+00:00)", True)
    except ValueError as exc:
        check(f"{label}: timestamps are UTC (+00:00)", False, str(exc))
        return []
    keys = Counter((r["location_key"], r["model"], r["timestamp_utc"]) for r in rows)
    check(f"{label}: no duplicate (location, model, timestamp)", max(keys.values(), default=0) == 1)
    check(f"{label}: locations known", {r["location_key"] for r in rows} <= set(LOCATIONS))
    for site in sorted({r["location_key"] for r in rows}):
        got = {t for r, t in zip(rows, stamps) if r["location_key"] == site}
        want = {start + timedelta(hours=h) for h in range(expected)}
        check(f"{label}: {site} has all {expected} season hours", got == want,
              {"missing": len(want - got), "extra": len(got - want)})
    invalid = sum(r["is_valid"] != "True" for r in rows)
    check(f"{label}: invalid records are flagged with issues",
          all(r["quality_issues"] for r in rows if r["is_valid"] != "True"), {"invalid": invalid})
    return [{
        "location_key": r["location_key"], "source": r["source"], "model": r["model"], "data_type": "historical",
        "timestamp_utc": r["timestamp_utc"], "season_key": season_key,
        "temperature_c": float(r["temperature_c"]) if r["temperature_c"] not in ("", "None") else None,
        "relative_humidity_pct": float(r["relative_humidity_pct"]) if r["relative_humidity_pct"] not in ("", "None") else None,
        "is_valid": r["is_valid"] == "True", "retrieved_at_utc": r["retrieved_at_utc"],
    } for r in rows]


# ---------------------------------------------------------------- forecast


def check_forecast_snapshots(paths: Iterable[Path], check: Check) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    paths = sorted(paths)
    check("forecast: at least one raw snapshot", bool(paths), {"files": len(paths)})
    for p in paths:
        env = json.loads(p.read_text(encoding="utf-8"))
        meta = env["metadata"]
        loc = LOCATIONS[meta["location_key"]]
        recs = fc.parse_forecast(env["response"], loc, _utc(meta["retrieved_at_utc"]), meta["model"])
        ok = (meta["data_type"] == "forecast" and meta["model_run_time_utc"] is None
              and all(r["model_run_time_utc"] is None for r in recs))
        check(f"forecast: {p.name} parses, data_type forecast, run time null", ok, {"hours": len(recs)})
        hours = meta["request_params"].get("forecast_hours")
        if hours:
            check(f"forecast: {p.name} has {hours} hours", len(recs) == hours)
        records.extend(recs)
    keys = Counter((r["location_key"], r["model"], r["valid_time_utc"], r["retrieved_at_utc"]) for r in records)
    check("forecast: no duplicate (location, model, valid_time, retrieved_at)", max(keys.values(), default=0) == 1)
    return records


def check_revisions(revisions: List[Dict[str, Any]], runs: List[Dict[str, Any]], check: Check) -> None:
    keys = Counter((r["location_key"], r["model"], r["valid_time_utc"], r["revision"]) for r in revisions)
    check("revisions: no duplicate (location, model, valid_time, revision)", max(keys.values(), default=0) == 1,
          {"revisions": len(revisions)})
    chains: Dict[Tuple, List[int]] = defaultdict(list)
    for r in revisions:
        chains[(r["location_key"], r["model"], r["valid_time_utc"])].append(r["revision"])
    check("revisions: numbers are 1..n per key", all(v == list(range(1, len(v) + 1)) for v in chains.values()))
    typed = [r for r in revisions if "change_type" in r]
    check("revisions: change_type matches revision number",
          all((r["change_type"] == "first_observation") == (r["revision"] == 1) for r in typed),
          {"with_change_type": len(typed), "older_lines_without_change_type": len(revisions) - len(typed)})
    check("revisions: model_run_time_utc is null", all(r.get("model_run_time_utc") is None for r in revisions))
    run_ids = Counter(r["run_id"] for r in runs)
    check("revisions: run ids unique in run log", max(run_ids.values(), default=0) == 1, {"runs": len(runs)})
    identical = [r for r in runs if r.get("identical_to_previous_run")]
    check("revisions: identical reruns wrote no revisions", all(r["revisions_written"] == 0 for r in identical),
          {"identical_runs": len(identical)})


# ---------------------------------------------------------------- GASTAT


def check_gastat(rows: List[Dict[str, Any]], check: Check) -> None:
    q = gastat_hajj.quality_checks(rows)
    check("gastat: quality checks passed", q["passed"], q["issues"] or None)
    check("gastat: 15 records (5 metrics x 3 seasons)", q["records"] == 15)
    check("gastat: seasonal only (no site or hour fields)",
          all("location_key" not in r and "timestamp_utc" not in r for r in rows)
          and {r["geographic_scope"] for r in rows} == {gastat_hajj.GEOGRAPHIC_SCOPE})
    check("gastat: all values metric_context_verified", q["verification_counts"].get(gastat_hajj.STATUS_CONTEXT) == 15,
          q["verification_counts"])


# ---------------------------------------------------------------- comparison and load readiness


def check_comparison(power: List[Dict[str, Any]], era5: List[Dict[str, Any]], season_key: str, check: Check) -> None:
    def as_cmp(rows):
        return [{**r, "timestamp_utc": _utc(r["timestamp_utc"]), "grid_cell": ("", "")} for r in rows]

    before = sorted(r["timestamp_utc"] for r in power + era5)
    try:
        result = cmp.compare_season(as_cmp(power), as_cmp(era5))
    except ValueError as exc:  # duplicate or non-UTC input: report it, do not crash
        check(f"comparison {season_key}: inputs accepted", False, str(exc))
        return
    after = sorted(r["timestamp_utc"] for r in power + era5)
    check(f"comparison {season_key}: timestamps not modified", before == after)
    check(f"comparison {season_key}: every site matched all hours",
          all(s["matched_hours"] == s["records"]["nasa-power"] == s["records"]["open-meteo-historical"]
              for s in result["sites"].values()),
          {site: s["matched_hours"] for site, s in result["sites"].items()})


def load_plan(historical: List[Dict[str, Any]], forecast: List[Dict[str, Any]], revisions: List[Dict[str, Any]],
              gastat: List[Dict[str, Any]], check: Check) -> Dict[str, int]:
    """Rows each proposed table would receive, and foreign-key resolution."""
    locations = set(LOCATIONS)
    seasons = set(hajj_seasons.SEASONS)
    sources = ({(r["source"], r["model"]) for r in historical} | {(r["source"], r["model"]) for r in forecast}
               | {(r["source"], r["model"]) for r in revisions} | {("gastat", None)})
    check("load: every location_key resolves",
          {r["location_key"] for r in historical + forecast + revisions} <= locations)
    check("load: every season_key resolves", {r["season_key"] for r in historical + gastat} <= seasons)
    check("load: historical and forecast never share a key",
          not ({(r["location_key"], r["model"]) for r in historical} & {(r["location_key"], r["model"]) for r in forecast}))
    return {"locations": len(locations), "hajj_seasons": len(seasons), "weather_sources (source, model)": len(sources),
            "weather_readings (historical)": len(historical), "forecast_snapshot_records": len(forecast),
            "forecast_revisions": len(revisions), "hajj_statistics": len(gastat)}


def run(raw_root: Path, state_dir: Path, forecast_dir: Path, gastat_csv: Path) -> Dict[str, Any]:
    check = Check()
    historical: List[Dict[str, Any]] = []
    by_season: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(dict)
    for name, (source, model, pattern) in HISTORICAL_SOURCES.items():
        for season_key in sorted(hajj_seasons.SEASONS):
            path = raw_root / pattern.format(season=season_key)
            if not check(f"{name} {season_key}: file present", path.exists(), str(path)):
                continue
            rows = list(csv.DictReader(path.open(encoding="utf-8")))
            recs = check_historical(rows, season_key, source, model, check, f"{name} {season_key}")
            by_season[season_key][name] = recs
            historical.extend(recs)
    keys = Counter((r["location_key"], r["source"], r["model"], r["timestamp_utc"]) for r in historical)
    check("historical: no duplicate across all files (location, source, model, timestamp)",
          max(keys.values(), default=0) == 1, {"records": len(historical)})
    for season_key, d in sorted(by_season.items()):
        if {"era5_land", "nasa_power"} <= set(d):
            check_comparison(d["nasa_power"], d["era5_land"], season_key, check)

    forecast = check_forecast_snapshots(forecast_dir.glob("open_meteo_forecast_*.json"), check)
    rev_path, runs_path = state_dir / "forecast_revisions.jsonl", state_dir / "forecast_runs.jsonl"
    revisions, runs = [], []
    if check("revisions: store present", rev_path.exists() and runs_path.exists(), str(state_dir)):
        from src.ingestion.forecast_revisions import RevisionStore
        store = RevisionStore(state_dir)
        revisions, runs = store.revisions(), store.runs()
        check_revisions(revisions, runs, check)

    gastat: List[Dict[str, Any]] = []
    if check("gastat: file present", gastat_csv.exists(), str(gastat_csv)):
        gastat = gastat_hajj.read_csv(gastat_csv)
        check_gastat(gastat, check)

    plan = load_plan(historical, forecast, revisions, gastat, check)
    return {"generated_at_utc": datetime.now(UTC).isoformat(),
            "scope": "data collection layer only; no database was used",
            "passed": not check.failed, "checks_run": len(check.results), "checks_failed": check.failed,
            "load_plan_rows": plan, "checks": check.results}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Offline smoke test of all ingestion outputs.")
    parser.add_argument("--raw-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--state-dir", type=Path, default=Path("data/state"))
    parser.add_argument("--forecast-dir", type=Path, default=Path("data/raw/open_meteo_forecast"))
    parser.add_argument("--gastat-csv", type=Path, default=Path("data/raw/gastat/gastat_hajj_statistics.csv"))
    parser.add_argument("--report", type=Path, default=None, help="optional JSON output path")
    args = parser.parse_args(argv)
    result = run(args.raw_root, args.state_dir, args.forecast_dir, args.gastat_csv)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("passed", "checks_run", "checks_failed", "load_plan_rows")}, indent=2,
                     default=str))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
