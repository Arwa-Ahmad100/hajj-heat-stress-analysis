"""Forecast change tracking between repeated collections.

Status: TESTED (tests/test_forecast_revisions.py, offline).

Idea
    Every collection is a SNAPSHOT: what the API returned at `retrieved_at_utc`.
    For each logical key (location_key, model, valid_time_utc) we keep a chain of REVISIONS.
    A revision line is written only when the forecast VALUES for the key are new or different:
        change_type = "first_observation"  the first time we ever see this key (revision 1)
        change_type = "value_changed"      the temperature and/or humidity differ from the
                                           latest stored revision (revision 2, 3, ...)
    Values are compared exactly as returned by the API (0.1 degC, 1 %), without tolerance.

What a revision is NOT
    It is not a model run. It records "the first collection in which we saw these values".
    model_run_time_utc stays null, because the Forecast API does not report it, and the
    collection time is never used in its place.

Fingerprints
    value_fingerprint: SHA-256 of the canonical JSON of the two values only. It contains no
                       retrieval time, no file name, and no run id.
    snapshot_fingerprint: SHA-256 over all (location, model, valid_time, values) of one
                       collection, sorted; it also excludes retrieval time.

Storage (simple and testable; PostgreSQL comes later)
    <state_dir>/forecast_revisions.jsonl  append-only, one line per first observation or change
    <state_dir>/forecast_runs.jsonl       append-only, one line per collection run

Reliability
    - Each run's lines are written with ONE write call, then flushed and fsync'ed.
    - Revisions are written before the run line. If the process stops in between, the next
      run compares values again, finds them unchanged, and writes no duplicates.
    - Applying the same run_id twice writes nothing the second time.
    - If a write was cut off, the last line has no newline. Before the next append, that
      fragment is moved to <file>.partial-<n> and removed from the store, so later lines stay
      valid JSON. A broken line in the MIDDLE of a file is never skipped silently: reading
      raises CorruptStoreError.
Retention policy: docs/forecast_collection.md, section 5.
"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

Key = Tuple[str, str, str]  # (location_key, model, valid_time_utc ISO)


class CorruptStoreError(Exception):
    """A complete line in a JSONL store is not valid JSON."""


def value_fingerprint(temperature_c: Any, relative_humidity_pct: Any) -> str:
    canonical = json.dumps({"relative_humidity_pct": relative_humidity_pct, "temperature_c": temperature_c},
                           sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_key(record: Dict[str, Any]) -> Key:
    return (record["location_key"], record["model"], _iso(record["valid_time_utc"]))


def snapshot_fingerprint(records: Iterable[Dict[str, Any]]) -> str:
    rows = sorted(
        (r["location_key"], r["model"], _iso(r["valid_time_utc"]), r["temperature_c"], r["relative_humidity_pct"])
        for r in records
    )
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("utf-8")).hexdigest()


def _iso(value: Any) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _changed_fields(previous: Dict[str, Any], record: Dict[str, Any]) -> List[str]:
    return [f for f in ("temperature_c", "relative_humidity_pct") if previous[f] != record[f]]


class RevisionStore:
    """Append-only JSON Lines store of forecast revisions and collection runs."""

    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.revisions_path = self.state_dir / "forecast_revisions.jsonl"
        self.runs_path = self.state_dir / "forecast_runs.jsonl"

    # ---------- reading

    @staticmethod
    def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
        """Complete lines only. A trailing fragment without newline (an interrupted write) is ignored."""
        if not path.exists():
            return []
        text = path.read_text(encoding="utf-8")
        complete = text.split("\n")[:-1]  # the last element is "" or an unfinished fragment
        rows = []
        for number, line in enumerate(complete, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise CorruptStoreError(f"{path} line {number} is not valid JSON: {exc}") from exc
        return rows

    def revisions(self) -> List[Dict[str, Any]]:
        return self._read_jsonl(self.revisions_path)

    def runs(self) -> List[Dict[str, Any]]:
        return self._read_jsonl(self.runs_path)

    def latest(self) -> Dict[Key, Dict[str, Any]]:
        """The most recent revision per key."""
        latest: Dict[Key, Dict[str, Any]] = {}
        for rev in self.revisions():
            latest[(rev["location_key"], rev["model"], rev["valid_time_utc"])] = rev
        return latest

    def history(self, location_key: str, model: str, valid_time_utc: Any) -> List[Dict[str, Any]]:
        key = (location_key, model, _iso(valid_time_utc))
        return [r for r in self.revisions() if (r["location_key"], r["model"], r["valid_time_utc"]) == key]

    # ---------- writing

    @staticmethod
    def _repair_tail(path: Path) -> Optional[Path]:
        """Move an unfinished last line (no trailing newline) aside so the next append starts clean."""
        if not path.exists():
            return None
        data = path.read_bytes()
        if not data or data.endswith(b"\n"):
            return None
        cut = data.rfind(b"\n") + 1  # 0 when the whole file is one fragment
        n = 1
        while (side := path.with_name(f"{path.name}.partial-{n}")).exists():
            n += 1
        side.write_bytes(data[cut:])
        with path.open("r+b") as f:
            f.truncate(cut)
        return side

    def _append(self, path: Path, rows: List[Dict[str, Any]]) -> None:
        if not rows:
            return
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self._repair_tail(path)
        payload = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
        with path.open("a", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())

    def apply(
        self,
        records: List[Dict[str, Any]],
        run_id: str,
        retrieved_at_utc: datetime,
        raw_files: Dict[str, str],
    ) -> Dict[str, Any]:
        """Compare one collection with the stored state and append only first observations and changes.

        Records whose temperature or humidity is missing are not turned into revisions (there is
        no complete forecast value to track); they are counted as skipped.
        Raises ValueError if the collection contains the same key twice.
        """
        keys = [record_key(r) for r in records]
        if len(keys) != len(set(keys)):
            raise ValueError("collection contains duplicate (location_key, model, valid_time_utc) keys")
        if retrieved_at_utc.tzinfo is None:
            raise ValueError("retrieved_at_utc must be timezone-aware")

        previous_runs = self.runs()
        if any(run["run_id"] == run_id for run in previous_runs):
            return {"run_id": run_id, "already_applied": True, "revisions_written": 0, "changes": []}

        latest = self.latest()
        new_rows: List[Dict[str, Any]] = []
        counts = {"first_observations": 0, "changed": 0, "unchanged": 0, "skipped_missing_values": 0}
        changes: List[Dict[str, Any]] = []
        for r in records:
            if r["temperature_c"] is None or r["relative_humidity_pct"] is None:
                counts["skipped_missing_values"] += 1
                continue
            key = record_key(r)
            fp = value_fingerprint(r["temperature_c"], r["relative_humidity_pct"])
            previous = latest.get(key)
            if previous is not None and previous["value_fingerprint"] == fp:
                counts["unchanged"] += 1
                continue
            first = previous is None
            changed_fields = [] if first else _changed_fields(previous, r)
            counts["first_observations" if first else "changed"] += 1
            new_rows.append({
                "location_key": key[0],
                "model": key[1],
                "valid_time_utc": key[2],
                "revision": 1 if first else previous["revision"] + 1,
                "change_type": "first_observation" if first else "value_changed",
                "changed_fields": changed_fields,
                "temperature_c": r["temperature_c"],
                "relative_humidity_pct": r["relative_humidity_pct"],
                "value_fingerprint": fp,
                "previous_value_fingerprint": None if first else previous["value_fingerprint"],
                "first_seen_at_utc": retrieved_at_utc.isoformat(),
                "first_seen_run_id": run_id,
                "raw_file": raw_files.get(key[0]),
                "model_run_time_utc": None,
                "data_type": "forecast",
                "source": r["source"],
            })
            if not first:
                changes.append({
                    "location_key": key[0], "model": key[1], "valid_time_utc": key[2],
                    "changed_fields": changed_fields,
                    "from": {"temperature_c": previous["temperature_c"],
                             "relative_humidity_pct": previous["relative_humidity_pct"]},
                    "to": {"temperature_c": r["temperature_c"], "relative_humidity_pct": r["relative_humidity_pct"]},
                })

        snap = snapshot_fingerprint(records)
        last = previous_runs[-1] if previous_runs else None
        run_row = {
            "run_id": run_id,
            "retrieved_at_utc": retrieved_at_utc.isoformat(),
            "snapshot_fingerprint": snap,
            "identical_to_previous_run": bool(last and last["snapshot_fingerprint"] == snap),
            "previous_run_id": last["run_id"] if last else None,
            "records": len(records),
            **counts,
            "revisions_written": len(new_rows),
            "raw_files": raw_files,
        }
        self._append(self.revisions_path, new_rows)  # revisions first: a crash before the run line
        self._append(self.runs_path, [run_row])      # only leaves revisions that a rerun will match
        return {**run_row, "already_applied": False, "changes": changes}
