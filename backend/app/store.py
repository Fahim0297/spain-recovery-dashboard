"""Local cache of every series (SQLite), plus a log of each fetch attempt.

If a source is down, the dashboard keeps serving the last good data and marks it stale.
On first run the cache is seeded from the bundled snapshot in data/snapshot/, so the app
works even before (or without) any live fetch.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_DB = DATA_DIR / "cache" / "store.sqlite"
SNAPSHOT_DIR = DATA_DIR / "snapshot"

FREQ_CODES = {"daily": "D", "monthly": "M", "quarterly": "Q"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS series (
    id TEXT PRIMARY KEY,
    frequency TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    series_id TEXT NOT NULL,
    period TEXT NOT NULL,
    value REAL NOT NULL,
    PRIMARY KEY (series_id, period)
);
CREATE TABLE IF NOT EXISTS fetches (
    series_id TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    ok INTEGER NOT NULL,
    message TEXT
);
"""


class Store:
    def __init__(self, path: Path = DEFAULT_DB) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._connect() as con:
            con.executescript(SCHEMA)

    # ---------- series ----------

    def save(self, series_id: str, data: pd.Series, frequency: str, replace: bool = True) -> None:
        """Store a series. replace=True overwrites it (sources revise history);
        replace=False upserts, used for incremental daily updates."""
        rows = [(series_id, _period_key(p, frequency), float(v)) for p, v in data.dropna().items()]
        with self._connect() as con:
            con.execute(
                "INSERT INTO series (id, frequency) VALUES (?, ?) "
                "ON CONFLICT(id) DO UPDATE SET frequency = excluded.frequency",
                (series_id, frequency),
            )
            if replace:
                con.execute("DELETE FROM observations WHERE series_id = ?", (series_id,))
            con.executemany(
                "INSERT INTO observations (series_id, period, value) VALUES (?, ?, ?) "
                "ON CONFLICT(series_id, period) DO UPDATE SET value = excluded.value",
                rows,
            )

    def load(self, series_id: str) -> pd.Series:
        with self._connect() as con:
            row = con.execute("SELECT frequency FROM series WHERE id = ?", (series_id,)).fetchone()
            if row is None:
                return pd.Series(dtype=float)
            obs = con.execute(
                "SELECT period, value FROM observations WHERE series_id = ? ORDER BY period",
                (series_id,),
            ).fetchall()
        frequency = row[0]
        index = [_parse_period(p, frequency) for p, _ in obs]
        if frequency == "daily":
            index = pd.DatetimeIndex(index)
        return pd.Series([v for _, v in obs], index=index, dtype=float)

    def series_ids(self) -> list[str]:
        with self._connect() as con:
            return [r[0] for r in con.execute("SELECT id FROM series ORDER BY id")]

    def is_empty(self) -> bool:
        return not self.series_ids()

    # ---------- fetch log ----------

    def log_fetch(self, series_id: str, ok: bool, message: str = "") -> None:
        with self._connect() as con:
            con.execute(
                "INSERT INTO fetches (series_id, fetched_at, ok, message) VALUES (?, ?, ?, ?)",
                (series_id, _now(), int(ok), message),
            )

    def fetch_status(self, series_id: str) -> dict:
        """Last attempt and last success for one series."""
        with self._connect() as con:
            last = con.execute(
                "SELECT fetched_at, ok, message FROM fetches WHERE series_id = ? "
                "ORDER BY rowid DESC LIMIT 1",
                (series_id,),
            ).fetchone()
            good = con.execute(
                "SELECT fetched_at FROM fetches WHERE series_id = ? AND ok = 1 "
                "ORDER BY rowid DESC LIMIT 1",
                (series_id,),
            ).fetchone()
        return {
            "last_attempt": last[0] if last else None,
            "last_attempt_ok": bool(last[1]) if last else None,
            "last_error": last[2] if last and not last[1] else None,
            "last_success": good[0] if good else None,
        }

    # ---------- snapshot ----------

    def seed_from_snapshot(self, directory: Path = SNAPSHOT_DIR) -> int:
        """Load the bundled CSV snapshot. Returns the number of series loaded."""
        manifest_path = directory / "manifest.json"
        if not manifest_path.exists():
            return 0
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for series_id, meta in manifest["series"].items():
            frame = pd.read_csv(directory / f"{series_id}.csv", dtype={"period": str})
            frequency = meta["frequency"]
            index = [_parse_period(p, frequency) for p in frame["period"]]
            if frequency == "daily":
                index = pd.DatetimeIndex(index)
            self.save(series_id, pd.Series(frame["value"].values, index=index), frequency)
            self.log_fetch(series_id, True, f"seeded from snapshot built {manifest['built_at']}")
        return len(manifest["series"])

    def export_snapshot(self, directory: Path = SNAPSHOT_DIR, notes: str = "") -> None:
        directory.mkdir(parents=True, exist_ok=True)
        manifest = {"built_at": _now(), "notes": notes, "series": {}}
        with self._connect() as con:
            freqs = dict(con.execute("SELECT id, frequency FROM series ORDER BY id").fetchall())
        for series_id, frequency in freqs.items():
            data = self.load(series_id)
            frame = pd.DataFrame(
                {"period": [_period_key(p, frequency) for p in data.index], "value": data.values}
            )
            frame.to_csv(directory / f"{series_id}.csv", index=False)
            manifest["series"][series_id] = {
                "frequency": frequency,
                "first": frame["period"].iloc[0],
                "last": frame["period"].iloc[-1],
                "rows": len(frame),
            }
        (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per operation: commits on success, rolls back on error, always closes."""
        con = sqlite3.connect(self.path)
        try:
            with con:
                yield con
        finally:
            con.close()


def _period_key(period, frequency: str) -> str:
    if frequency == "daily":
        return pd.Timestamp(period).strftime("%Y-%m-%d")
    return str(pd.Period(period, FREQ_CODES[frequency]))


def _parse_period(key: str, frequency: str):
    if frequency == "daily":
        return pd.Timestamp(key)
    return pd.Period(key, FREQ_CODES[frequency])


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
