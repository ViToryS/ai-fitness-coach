from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


class Database:

    def __init__(self, path: str | Path = "ai_trainer.db"):
        self.path = Path(path)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self._conn:
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    data TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workouts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_name TEXT,
                    exercise TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    reps INTEGER DEFAULT 0,
                    sets INTEGER DEFAULT 0,
                    notes TEXT
                );
            """)

    def save_profile(self, name: str, profile: dict[str, Any]):
        now = datetime.utcnow().isoformat()
        data = json.dumps(profile, ensure_ascii=False)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO profiles (name, data, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    data = excluded.data,
                    updated_at = excluded.updated_at
                """,
                (name, data, now, now),
            )

    def load_profile(self, name: str) -> Optional[dict[str, Any]]:
        row = self._conn.execute(
            "SELECT data FROM profiles WHERE name = ?", (name,)
        ).fetchone()
        return json.loads(row["data"]) if row else None

    def list_profiles(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT name FROM profiles ORDER BY name"
        ).fetchall()
        return [row["name"] for row in rows]

    def delete_profile(self, name: str):
        with self._conn:
            self._conn.execute("DELETE FROM profiles WHERE name = ?", (name,))

    def save_setting(self, key: str, value: Any):
        now = datetime.utcnow().isoformat()
        data = json.dumps(value, ensure_ascii=False)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, data, now),
            )

    def load_setting(self, key: str, default: Any = None) -> Any:
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return json.loads(row["value"]) if row else default

    def save_workout(
        self,
        exercise: str,
        reps: int,
        sets: int,
        profile_name: str | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
        notes: str | None = None,
    ):
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO workouts
                    (profile_name, exercise, started_at, finished_at, reps, sets, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_name,
                    exercise,
                    started_at or datetime.utcnow().isoformat(),
                    finished_at or datetime.utcnow().isoformat(),
                    reps,
                    sets,
                    notes,
                ),
            )

    def close(self):
        self._conn.close()