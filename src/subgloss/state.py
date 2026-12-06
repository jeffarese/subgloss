"""Run state in one SQLite file (<data_dir>/subgloss.db).

videos   one row per video seen: status (ok / partial / none / failed), source kind, hint counts
context  verdicts of the context check: (video, cue start, key) -> gloss, "" = dropped
hints    every hint a file shows, with its line: a per-film vocabulary list
meta     every track name ever used, so renamed tracks are still recognised and cleaned up
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY, path TEXT NOT NULL, status TEXT NOT NULL, kind TEXT,
  detail TEXT, counts TEXT, updated TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS context (
  video TEXT, start_ms INTEGER, key TEXT, gloss TEXT NOT NULL,
  PRIMARY KEY (video, start_ms, key));
CREATE TABLE IF NOT EXISTS hints (
  video TEXT, start_ms INTEGER, key TEXT, surface TEXT, level INTEGER,
  levels TEXT, line TEXT, prev TEXT, gloss TEXT,
  PRIMARY KEY (video, start_ms, key));
CREATE INDEX IF NOT EXISTS hints_key ON hints(key);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


class State:
    """One connection shared by the worker and the status page's threads; every
    statement runs under the lock."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=30)
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript(SCHEMA)

    def _q(self, sql: str, args=()) -> list[tuple]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def close(self) -> None:
        self.db.close()

    def set_video(self, vid: str, path: str, status: str, kind: str = "", detail: str = "",
                  counts: str = "") -> None:
        with self.lock, self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO videos (id, path, status, kind, detail, counts, updated) "
                "VALUES (?,?,?,?,?,?,datetime('now'))", (vid, path, status, kind, detail, counts))

    def video(self, vid: str) -> dict | None:
        r = self._q("SELECT id, path, status, kind, detail, counts, updated FROM videos WHERE id=?", (vid,))
        return dict(zip(("id", "path", "status", "kind", "detail", "counts", "updated"), r[0])) if r else None

    @staticmethod
    def age_hours(row: dict) -> float:
        then = datetime.fromisoformat(row["updated"]).replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - then).total_seconds() / 3600

    def context(self, vid: str) -> dict[tuple[int, str], str]:
        return {(s, k): g for s, k, g in self._q("SELECT start_ms, key, gloss FROM context WHERE video=?", (vid,))}

    def save_context(self, vid: str, verdicts: dict[tuple[int, str], str]) -> None:
        with self.lock, self.db:
            self.db.executemany("INSERT OR REPLACE INTO context VALUES (?,?,?,?)",
                                [(vid, s, k, g) for (s, k), g in verdicts.items()])

    def save_hints(self, vid: str, rows: list[tuple]) -> None:
        """rows: (start_ms, key, surface, level, levels, line, prev, gloss)."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM hints WHERE video=?", (vid,))
            self.db.executemany("INSERT OR REPLACE INTO hints VALUES (?,?,?,?,?,?,?,?,?)",
                                [(vid, *r) for r in rows])

    def known_names(self) -> set[str]:
        r = self._q("SELECT value FROM meta WHERE key='file_names'")
        return set(json.loads(r[0][0])) if r else set()

    def remember_names(self, names: set[str]) -> None:
        allnames = sorted(self.known_names() | set(names))
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('file_names', ?)", (json.dumps(allnames),))

    def summary(self) -> dict:
        counts = dict(self._q("SELECT status, count(*) FROM videos GROUP BY status"))
        recent = [dict(zip(("path", "status", "counts", "updated"), r)) for r in self._q(
            "SELECT path, status, counts, updated FROM videos ORDER BY updated DESC LIMIT 15")]
        hints = self._q("SELECT count(*) FROM hints")[0][0]
        return {"videos": counts, "hints": hints, "recent": recent}

    def vocabulary(self, vid: str) -> list[tuple]:
        return self._q("SELECT start_ms, surface, level, gloss, line FROM hints WHERE video=? ORDER BY start_ms",
                       (vid,))
