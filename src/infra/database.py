import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from src.infra.app_logging import get_logger

logger = get_logger("database")

SCHEMA_VERSION = 2
BACKUPS_TO_KEEP = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workouts (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    duration_sec REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS workout_exercises (
    id INTEGER PRIMARY KEY,
    workout_id INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    exercise_id INTEGER REFERENCES exercises(id) ON DELETE SET NULL,
    exercise_name_snapshot TEXT NOT NULL,
    settings_snapshot_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sets (
    id INTEGER PRIMARY KEY,
    workout_exercise_id INTEGER NOT NULL
        REFERENCES workout_exercises(id) ON DELETE CASCADE,
    rep_count INTEGER NOT NULL,
    performed_count INTEGER NOT NULL,
    reps_with_errors INTEGER NOT NULL,
    hold_sec REAL NOT NULL,
    correct_hold_sec REAL NOT NULL,
    duration_sec REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS repetitions (
    id INTEGER PRIMARY KEY,
    set_id INTEGER NOT NULL REFERENCES sets(id) ON DELETE CASCADE,
    rep_no INTEGER NOT NULL,
    ended_at TEXT NOT NULL,
    is_counted INTEGER NOT NULL,
    has_errors INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS deviations (
    id INTEGER PRIMARY KEY,
    set_id INTEGER NOT NULL REFERENCES sets(id) ON DELETE CASCADE,
    repetition_id INTEGER REFERENCES repetitions(id) ON DELETE SET NULL,
    deviation_code TEXT NOT NULL,
    name TEXT NOT NULL,
    measured_value REAL,
    unit TEXT,
    occurred_at TEXT NOT NULL,
    duration_sec REAL
);
CREATE TABLE IF NOT EXISTS angle_ranges (
    exercise_code TEXT NOT NULL,
    range_key TEXT NOT NULL,
    min_value REAL NOT NULL,
    max_value REAL NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (exercise_code, range_key)
);
CREATE INDEX IF NOT EXISTS idx_workouts_started ON workouts(started_at);
CREATE INDEX IF NOT EXISTS idx_sets_exercise ON sets(workout_exercise_id);
CREATE INDEX IF NOT EXISTS idx_repetitions_set ON repetitions(set_id);
CREATE INDEX IF NOT EXISTS idx_deviations_set ON deviations(set_id);
"""

ADDED_COLUMNS = (
    ("repetitions", "quality_score", "REAL"),
    ("sets", "avg_score", "REAL"),
    ("sets", "auto_finished", "INTEGER NOT NULL DEFAULT 0"),
)


def default_database_path() -> Path:
    base = os.environ.get("APPDATA")

    if base:
        return Path(base) / "AITrainer" / "ai_trainer.db"

    return Path.home() / ".ai_trainer" / "ai_trainer.db"


class Database:

    def __init__(self, path=None):
        self.path = Path(path) if path else default_database_path()
        self.warning = None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._prepare()

    def _prepare(self):
        if self.path.exists():
            try:
                with self._connect() as connection:
                    result = connection.execute(
                        "PRAGMA quick_check"
                    ).fetchone()[0]

                if result != "ok":
                    raise sqlite3.DatabaseError(result)

                self._backup()
            except sqlite3.OperationalError:
                raise
            except sqlite3.DatabaseError:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                damaged = self.path.with_name(
                    f"{self.path.stem}_damaged_{stamp}.db"
                )
                self.path.replace(damaged)
                self.warning = (
                    f"База данных повреждена и сохранена как {damaged}. "
                    f"Создана новая."
                )
                logger.error("База повреждена, создана новая", exc_info=True)

        with self._connect() as connection:
            connection.executescript(SCHEMA)
            self._add_columns(connection)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @staticmethod
    def _add_columns(connection):
        for table, column, definition in ADDED_COLUMNS:
            existing = {
                row[1]
                for row in connection.execute(f"PRAGMA table_info({table})")
            }

            if column not in existing:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                )

    def load_ranges(self, exercise_code: str) -> dict:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT range_key, min_value, max_value FROM angle_ranges "
                "WHERE exercise_code = ?",
                (exercise_code,),
            ).fetchall()

        return {key: (low, high) for key, low, high in rows}

    def save_range(self, exercise_code, key, minimum, maximum):
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO angle_ranges (exercise_code, range_key, "
                "min_value, max_value, updated_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(exercise_code, range_key) DO UPDATE SET "
                "min_value = excluded.min_value, "
                "max_value = excluded.max_value, "
                "updated_at = excluded.updated_at",
                (
                    exercise_code,
                    key,
                    minimum,
                    maximum,
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )

    def delete_ranges(self, exercise_code):
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM angle_ranges WHERE exercise_code = ?",
                (exercise_code,),
            )

    def _backup(self):
        folder = self.path.parent / "backups"
        folder.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = folder / f"{self.path.stem}_{stamp}.db"

        with self._connect() as source:
            copy = sqlite3.connect(target)

            try:
                source.backup(copy)
            finally:
                copy.close()

        copies = sorted(folder.glob(f"{self.path.stem}_*.db"))

        for old in copies[:-BACKUPS_TO_KEEP]:
            old.unlink(missing_ok=True)

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=5)

        try:
            connection.execute("PRAGMA foreign_keys = ON")

            with connection:
                yield connection
        finally:
            connection.close()

    def load_settings(self) -> dict:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT key, value_json FROM app_settings"
            ).fetchall()

        values = {}

        for key, value in rows:
            try:
                values[key] = json.loads(value)
            except json.JSONDecodeError:
                continue

        return values

    def save_settings(self, values: dict):
        now = datetime.now().isoformat(timespec="seconds")

        with self._connect() as connection:
            connection.executemany(
                "INSERT INTO app_settings (key, value_json, updated_at) "
                "VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET "
                "value_json = excluded.value_json, "
                "updated_at = excluded.updated_at",
                [
                    (key, json.dumps(value, ensure_ascii=False), now)
                    for key, value in values.items()
                ],
            )

    def save_session(self, session: dict, workout_id=None) -> int:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO exercises (code, name) VALUES (?, ?) "
                "ON CONFLICT(code) DO UPDATE SET name = excluded.name",
                (session["exercise_code"], session["exercise_name"]),
            )
            exercise_id = connection.execute(
                "SELECT id FROM exercises WHERE code = ?",
                (session["exercise_code"],),
            ).fetchone()[0]
            workout_id = self._save_workout(connection, session, workout_id)
            settings_json = json.dumps(
                session["settings"], ensure_ascii=False
            )
            row = connection.execute(
                "SELECT id FROM workout_exercises WHERE workout_id = ? "
                "AND exercise_id = ? AND settings_snapshot_json = ?",
                (workout_id, exercise_id, settings_json),
            ).fetchone()

            if row:
                workout_exercise_id = row[0]
            else:
                workout_exercise_id = connection.execute(
                    "INSERT INTO workout_exercises (workout_id, exercise_id, "
                    "exercise_name_snapshot, settings_snapshot_json) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        workout_id,
                        exercise_id,
                        session["exercise_name"],
                        settings_json,
                    ),
                ).lastrowid

            set_id = connection.execute(
                "INSERT INTO sets (workout_exercise_id, rep_count, "
                "performed_count, reps_with_errors, hold_sec, "
                "correct_hold_sec, duration_sec, avg_score, auto_finished) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    workout_exercise_id,
                    session["rep_count"],
                    len(session["repetitions"]),
                    session["reps_with_errors"],
                    session["hold_sec"],
                    session["correct_hold_sec"],
                    session["duration_sec"],
                    session["avg_score"],
                    int(session["auto_finished"]),
                ),
            ).lastrowid
            repetition_ids = {}

            for rep in session["repetitions"]:
                repetition_ids[rep["number"]] = connection.execute(
                    "INSERT INTO repetitions (set_id, rep_no, ended_at, "
                    "is_counted, has_errors, quality_score) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        set_id,
                        rep["number"],
                        rep["ended_at"],
                        int(rep["counted"]),
                        int(rep["has_errors"]),
                        rep["score"],
                    ),
                ).lastrowid

            connection.executemany(
                "INSERT INTO deviations (set_id, repetition_id, "
                "deviation_code, name, measured_value, unit, occurred_at, "
                "duration_sec) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        set_id,
                        repetition_ids.get(item["rep_no"]),
                        item["code"],
                        item["name"],
                        item["value"],
                        item["unit"],
                        item["occurred_at"],
                        item["duration_sec"],
                    )
                    for item in session["deviations"]
                ],
            )

        return workout_id

    @staticmethod
    def _save_workout(connection, session, workout_id):
        if workout_id is not None:
            updated = connection.execute(
                "UPDATE workouts SET ended_at = ?, "
                "duration_sec = duration_sec + ? WHERE id = ?",
                (session["ended_at"], session["duration_sec"], workout_id),
            ).rowcount

            if updated:
                return workout_id

        return connection.execute(
            "INSERT INTO workouts (started_at, ended_at, duration_sec) "
            "VALUES (?, ?, ?)",
            (
                session["started_at"],
                session["ended_at"],
                session["duration_sec"],
            ),
        ).lastrowid

    def recent_sessions(self, limit=20) -> list[dict]:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT s.id AS set_id, w.id AS workout_id, w.started_at, "
                "s.avg_score, s.auto_finished, "
                "we.exercise_name_snapshot AS exercise, "
                "(SELECT count(*) FROM sets p "
                "JOIN workout_exercises pe ON pe.id = p.workout_exercise_id "
                "WHERE pe.workout_id = w.id "
                "AND pe.exercise_id = we.exercise_id "
                "AND p.id <= s.id) AS set_no, "
                "s.rep_count, s.performed_count, s.reps_with_errors, "
                "s.hold_sec, s.correct_hold_sec, s.duration_sec, "
                "(SELECT group_concat(line, '; ') FROM ("
                "SELECT name || ' x' || count(*) AS line FROM deviations "
                "WHERE set_id = s.id GROUP BY name)) AS errors "
                "FROM workouts w "
                "JOIN workout_exercises we ON we.workout_id = w.id "
                "JOIN sets s ON s.workout_exercise_id = we.id "
                "ORDER BY s.id DESC LIMIT ?",
                (limit,),
            ).fetchall()

        return [dict(row) for row in rows]

    def set_repetitions(self, set_id: int) -> list[dict]:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT r.rep_no, r.is_counted, r.quality_score, "
                "(SELECT group_concat(name, ', ') FROM deviations "
                "WHERE repetition_id = r.id) AS errors "
                "FROM repetitions r WHERE r.set_id = ? ORDER BY r.rep_no",
                (set_id,),
            ).fetchall()

        return [dict(row) for row in rows]
